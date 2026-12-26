"""Client for the Dellivery TMS: rate limit, retries, pagination and safe writes.

The TMS sometimes applies a write and then loses the response. Two things keep that
from becoming a double booking: every write carries an Idempotency-Key that never
changes for that write, and an error after an unclear attempt is checked against the
shipment before it is believed.
"""
import collections
import logging
import random
import re
import threading
import time

import httpx

from . import clock
from .config import settings

log = logging.getLogger("tms")


class TMSError(Exception):
    pass


class TMSRejected(TMSError):
    """The TMS understood the call and said no. Retrying will not help."""

    def __init__(self, status: int, body):
        self.status, self.body = status, body
        super().__init__(f"TMS said {status}: {self.message}")

    @property
    def message(self) -> str:
        b = self.body
        if isinstance(b, dict):
            err = b.get("error") or b.get("message") or b.get("detail") or b
            if isinstance(err, dict):
                err = err.get("message") or err.get("code") or err
            return str(err)
        return str(b)[:300]


class TMSUnavailable(TMSError):
    """No clear answer in time. For a write, it may or may not have been applied."""


class TMSBusy(TMSUnavailable):
    """The rate limit used up the time, so this does not say if the TMS works."""


class Health:
    """What the last real calls met. Reads can work while writes fail, so they are kept apart.

    Only a change to a shipment counts as a write. The calls that set the app up in the TMS (a sandbox tenant,
    a webhook) are kept as "setup", or a restart would show writes as working before anything was booked.
    """

    FRESH_S = 1800

    def __init__(self):
        self.seen = {k: {"last_ok": None, "last_error": None, "error": None} for k in ("reads", "writes", "setup")}

    def note(self, method: str, path: str, error: str | None = None) -> None:
        row = self.seen["reads" if method == "GET" else "writes" if path.startswith("/v1/shipments/") else "setup"]
        row.update({"last_ok": clock.ts()} if error is None else {"last_error": clock.ts(), "error": error})

    def report(self) -> dict:
        """state: unknown (nothing tried since the app started), ok, failing, or stale (worked, but not lately)."""
        out = {}
        for kind, row in self.seen.items():
            ok, bad = row["last_ok"], row["last_error"]
            state = "unknown" if not ok and not bad else "failing" if bad and bad >= (ok or 0) else "ok" if clock.ts() - ok < self.FRESH_S else "stale"
            out[kind] = {"state": state, **row}
        return out


class RateLimiter:
    """Sliding 60-second window per API key. Background calls leave room for customers."""

    def __init__(self, per_min: int, reserve: int = 10, monotonic=time.monotonic):
        self.monotonic = monotonic
        self.per_min, self.reserve = per_min, min(reserve, per_min - 1)
        self.hits: collections.deque = collections.deque()
        self.blocked_until = 0.0
        self.lock = threading.Lock()

    def wait_needed(self, background: bool) -> float:
        with self.lock:
            now = self.monotonic()
            while self.hits and now - self.hits[0] >= 60:
                self.hits.popleft()
            if now < self.blocked_until:
                return self.blocked_until - now
            cap = self.per_min - (self.reserve if background else 0)
            if len(self.hits) < cap:
                self.hits.append(now)
                return 0.0
            return 60 - (now - self.hits[len(self.hits) - cap]) + 0.02

    def block(self, seconds: float) -> None:
        with self.lock:
            self.blocked_until = max(self.blocked_until, self.monotonic() + seconds)


_limiters: dict[str, RateLimiter] = {}
_limiters_lock = threading.Lock()


def limiter_for(key: str) -> RateLimiter:
    with _limiters_lock:
        if key not in _limiters:
            _limiters[key] = RateLimiter(settings.tms_rate_per_min)
        return _limiters[key]


class TMSClient:
    def __init__(self, api_key: str, base_url: str | None = None, transport=None, sleep=time.sleep,
                 monotonic=time.monotonic, limiter: RateLimiter | None = None, health: Health | None = None):
        self.key, self.health, self.own_key = api_key, health or Health(), True
        self.sleep, self.monotonic = sleep, monotonic
        self.limiter = limiter or limiter_for(api_key)
        self.http = httpx.Client(
            base_url=base_url or settings.tms_base_url,
            timeout=settings.tms_timeout_s,
            headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
            transport=transport,
        )

    # ---- one call, with everything that can go wrong

    def request(self, method: str, path: str, **kw):
        try:
            data = self._request(method, path, **kw)
        except TMSRejected as exc:
            if exc.status not in (401, 403):
                self.health.note(method, path)  # a clear no is still an answer
            elif self.own_key:  # someone else's wrong key says nothing about ours
                self.health.note(method, path, f"{exc.status}, the TMS refused our key")
            raise
        except TMSBusy:
            raise
        except TMSUnavailable as exc:
            self.health.note(method, path, str(exc))
            raise
        self.health.note(method, path)
        return data

    def _request(self, method: str, path: str, *, body=None, params=None, idem_key=None,
                background=False, budget_s: float | None = None):
        budget = budget_s if budget_s is not None else (180 if background else settings.tms_inline_budget_s)
        deadline = self.monotonic() + budget
        headers = {"Idempotency-Key": idem_key} if idem_key else {}
        limiter = self.limiter
        # Waiting for the rate limit is not a fault, so it has its own allowance: one full window.
        patience = 65.0
        attempt, unclear = 0, False
        while True:
            wait = limiter.wait_needed(background)
            if wait > 0:
                if not background:
                    if wait > patience:
                        raise TMSBusy("the rate limit did not clear in time")
                    patience, deadline = patience - wait, deadline + wait
                elif self.monotonic() + wait > deadline:
                    raise TMSBusy("rate limit wait is longer than the time budget")
                self.sleep(wait)
                continue
            attempt += 1
            try:
                res = self.http.request(method, path, json=body, params=params, headers=headers)
            except httpx.HTTPError as exc:
                unclear, reason, pause = True, type(exc).__name__, self._backoff(attempt)
            else:
                if res.status_code == 429:
                    pause = self._retry_after(res)
                    limiter.block(pause)
                    log.info("%s %s was rate limited for %.1fs", method, self._safe(path), pause)
                    continue  # the wait happens at the top of the loop
                elif res.status_code >= 500:
                    unclear, reason, pause = True, str(res.status_code), self._backoff(attempt)
                elif res.status_code >= 400:
                    err = TMSRejected(res.status_code, self._json(res))
                    err.after_unclear = unclear
                    raise err
                else:
                    data = self._json(res)
                    if data is not None or not res.content:
                        return data if data is not None else {}
                    unclear, reason, pause = True, "unreadable body", self._backoff(attempt)
            log.info("%s %s attempt %s failed (%s), retry in %.1fs", method, self._safe(path), attempt, reason, pause)
            if self.monotonic() + pause > deadline:
                raise TMSUnavailable(f"gave up after {attempt} attempts, last: {reason}")
            self.sleep(pause)

    @staticmethod
    def _safe(path: str) -> str:
        return re.sub(r"/(shipments|pincodes)/[^/]+", r"/\1/…", path)

    @staticmethod
    def _backoff(attempt: int) -> float:
        return min(8.0, 0.4 * 2 ** (attempt - 1)) * random.uniform(0.6, 1.2)

    @staticmethod
    def _retry_after(res) -> float:
        try:
            return max(0.5, float(res.headers.get("Retry-After", 5)))
        except ValueError:
            return 5.0

    @staticmethod
    def _json(res):
        try:
            return res.json()
        except ValueError:
            return None

    # ---- reads

    @staticmethod
    def rows(page) -> list:
        if isinstance(page, list):
            return page
        for name in ("data", "items", "ndrs", "events", "results", "ndr"):
            value = page.get(name)
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                return [value]
        return [page] if "awb" in page else []

    def iter_ndrs(self, status="open", per_page=50, background=True):
        page = 1
        while page:
            data = self.request("GET", "/v1/ndr", background=background,
                                params={"status": status, "page": page, "per_page": per_page})
            yield from self.rows(data)
            following = data.get("next_page") if isinstance(data, dict) else None
            # A next page that does not move forward would loop for ever.
            page = int(following) if following and int(following) > page else None

    def find_ndr(self, awb: str, background=False) -> dict | None:
        rows = [r for r in self.rows(self.request("GET", "/v1/ndr", params={"awb": awb}, background=background))
                if str(r.get("awb")) == awb]
        if not rows:
            return None
        still_open = [r for r in rows if str(r.get("status", "open")).lower() == "open"]
        return max(still_open or rows, key=lambda r: str(r.get("attempted_at") or ""))

    def shipment(self, awb: str, background=False) -> dict:
        return self.request("GET", f"/v1/shipments/{awb}", background=background)

    def pincode(self, pin: str) -> dict:
        """Returns {serviceable: bool, city: str | None}."""
        try:
            data = self.request("GET", f"/v1/pincodes/{pin}", budget_s=20)
        except TMSRejected as exc:
            if exc.status in (400, 404, 422):
                return {"serviceable": False, "city": None}
            raise
        inner = data.get("data") if isinstance(data.get("data"), dict) else data
        ok = inner.get("serviceable", inner.get("is_serviceable", inner.get("available", True)))
        return {"serviceable": bool(ok), "city": inner.get("city")}

    # ---- writes

    PATHS = {"reattempt": "reattempt", "address": "address", "prepaid": "payment-mode",
             "rto": "rto", "opt_out": "opt-out"}

    def write(self, action: str, awb: str, payload: dict, idem_key: str, background=False,
              budget_s: float | None = None, maybe_applied=False):
        try:
            return self.request("POST", f"/v1/shipments/{awb}/{self.PATHS[action]}", body=payload,
                                idem_key=idem_key, background=background, budget_s=budget_s)
        except TMSRejected as exc:
            # "Already scheduled" straight after a lost response usually means our own write
            # landed. Look before telling the customer it failed.
            if (maybe_applied or getattr(exc, "after_unclear", False)) and self.landed(action, awb, payload):
                return {"reconciled": True}
            raise

    def landed(self, action: str, awb: str, payload: dict) -> bool:
        try:
            return self.shows(self.shipment(awb), action, payload)
        except TMSError:
            return False

    @staticmethod
    def shows(ship: dict, action: str, payload: dict) -> bool:
        """Does this shipment record hold this write?"""
        # Read the exact fields. The record always has an "opted_out" field and a timeline of
        # older bookings, so searching its whole text would find writes that never happened.
        if action == "reattempt":
            booked = ship.get("next_attempt") or {}
            return booked.get("date") == payload["date"] and booked.get("slot") == payload["slot"]
        if action == "address":
            saved = ship.get("address") or {}
            return saved.get("line1") == payload["line1"] and str(saved.get("pincode")) == payload["pincode"]
        if action == "prepaid":
            return str(ship.get("payment_mode") or "").upper().startswith("PREPAID")
        if action == "rto":
            return str(ship.get("status") or "").upper().startswith("RTO")
        return ship.get("opted_out") is True

    # ---- sandbox helpers

    @classmethod
    def create_tenant(cls, name: str, **kw) -> str:
        data = cls("", **kw).request("POST", "/v1/sandbox/tenants", body={"name": name}, budget_s=60)
        inner = data.get("data") if isinstance(data.get("data"), dict) else data
        for field in ("api_key", "key", "token", "apiKey"):
            if inner.get(field):
                return inner[field]
        raise TMSError("the tenant response had no key; fields: " + ", ".join(inner))

    def register_webhook(self, url: str):
        return self.request("POST", "/v1/webhooks", body={"url": url}, background=True)
