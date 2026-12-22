"""A stand-in TMS that follows the public docs, with faults we can switch on.

It is deliberately strict in one way: without an Idempotency-Key every call is applied
again, as Karan described, so a client that retries carelessly double books.
"""
import json
import random
import re
import uuid
from datetime import date, timedelta

import httpx

from app import clock


class MockTMS:
    def __init__(self, seed=1, p_500=0.0, p_lost=0.0, per_min=None, dedupe=True):
        self.rng = random.Random(seed)
        self.p_500, self.p_lost, self.per_min, self.dedupe = p_500, p_lost, per_min, dedupe
        self.ndrs: dict[str, dict] = {}
        self.ships: dict[str, dict] = {}
        self.keys: dict[str, tuple[int, dict]] = {}
        self.calls: list[tuple[str, str]] = []
        self.bad_pins = {"999999", "400099"}
        self.lose_next = 0
        self.fail_next = 0
        self.window = 0
        self.t = 0.0
        self.client_per_min = 10_000

    def add(self, awb="AWB1", reason="CUSTOMER_NOT_REACHABLE", remark="Phone switched off, no answer at door", lang="en", **kw):
        n = len(self.ndrs)
        self.ndrs[awb] = {
            "ndr_id": f"NDR-{awb}", "awb": awb, "brand": kw.get("brand", "Plum"), "reason_code": reason, "courier_remark": remark,
            "attempt_no": 1, "attempted_at": f"2026-12-21T10:{n % 60:02d}:00Z", "payment_mode": "COD", "cod_amount": 499, "status": "open",
            "customer": {"name": kw.get("name", "Kavya Sharma"), "phone": kw.get("phone", f"98{n:08d}"), "preferred_language": lang},
            "address": {"line1": "108, Civil Lines", "city": kw.get("city", "Mumbai"), "pincode": "400013"},
            "items": [{"sku": "S1", "name": "Kurta", "qty": 1}]}
        self.ships[awb] = {"awb": awb, "status": "ndr", "reattempts": [], "addresses": [], "payment_mode": "COD", "rto": 0, "opt_outs": 0}
        return self.ndrs[awb]

    def client_factory(self, key):
        from app.tms import RateLimiter, TMSClient
        # Sleeping moves a fake clock, so an outage of minutes takes no real time.
        return TMSClient(key, base_url="http://tms", transport=httpx.MockTransport(self.handle), sleep=self.sleep,
                         monotonic=lambda: self.t, limiter=RateLimiter(self.client_per_min, monotonic=lambda: self.t))

    def sleep(self, seconds):
        self.t += seconds

    def handle(self, req: httpx.Request) -> httpx.Response:
        path = req.url.path
        self.calls.append((req.method, path))
        if self.per_min is not None:
            self.window += 1
            if self.window > self.per_min:
                self.window = 0
                return httpx.Response(429, headers={"Retry-After": "1"}, json={"error": "rate limited"})
        if self.fail_next or self.rng.random() < self.p_500:
            self.fail_next = max(0, self.fail_next - 1)
            return httpx.Response(500, json={"error": "internal"})
        key = req.headers.get("Idempotency-Key")
        if req.method == "POST" and self.dedupe and key in self.keys:
            status, body = self.keys[key]
        else:
            status, body = self.route(req, path)
            if req.method == "POST" and key and status < 500:
                self.keys[key] = (status, body)
        if req.method == "POST" and (self.lose_next or self.rng.random() < self.p_lost):
            self.lose_next = max(0, self.lose_next - 1)
            if self.rng.random() < 0.5:
                raise httpx.ReadTimeout("lost", request=req)
            return httpx.Response(502, text="bad gateway")
        return httpx.Response(status, json=body)

    def route(self, req, path):
        body = json.loads(req.content or b"{}")
        q = req.url.params
        if path == "/v1/sandbox/tenants":
            return 201, {"api_key": uuid.uuid4().hex}
        if path == "/v1/sandbox/ndr":
            return 201, self.add(f"TEST{len(self.ndrs)}", reason=body["reason_code"], lang=body.get("language"), name=body.get("customer_name", "Test"))
        if path == "/v1/ndr":
            if q.get("awb"):
                return 200, {"data": [n for a, n in self.ndrs.items() if a == q["awb"]], "next_page": None}
            page, per = int(q.get("page", 1)), int(q.get("per_page", 50))
            rows = list(self.ndrs.values())
            return 200, {"data": rows[(page - 1) * per:page * per], "next_page": page + 1 if page * per < len(rows) else None}
        if m := re.fullmatch(r"/v1/pincodes/(\w+)", path):
            pin = m[1]
            return 200, {"pincode": pin, "serviceable": bool(re.fullmatch(r"[1-9]\d{5}", pin)) and pin not in self.bad_pins}
        m = re.fullmatch(r"/v1/shipments/([^/]+)(?:/(.+))?", path)
        if not m or m[1] not in self.ships:
            return 404, {"error": "not found"}
        ship, action = self.ships[m[1]], m[2]
        if req.method == "GET":
            return 200, ship
        if action == "reattempt":
            d, today = date.fromisoformat(body["date"]), clock.now().date()
            if d.weekday() == 6 or not today <= d <= today + timedelta(days=3) or body["slot"] not in ("morning", "afternoon", "evening"):
                return 422, {"error": "invalid date or slot"}
            if not self.dedupe and ship["reattempts"]:
                return 409, {"error": "re-attempt already scheduled"}
            ship["reattempts"].append(body)
        elif action == "address":
            if body["pincode"] in self.bad_pins:
                return 422, {"error": "pincode not serviceable"}
            ship["addresses"].append(body)
        elif action == "payment-mode":
            ship["payment_mode"] = body["mode"]
        elif action == "rto":
            ship["rto"] += 1
        elif action == "opt-out":
            ship["opt_outs"] += 1
        else:
            return 404, {"error": "not found"}
        return 200, {"ok": True}
