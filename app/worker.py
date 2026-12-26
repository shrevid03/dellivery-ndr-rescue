"""Background work: polling the TMS, first contact, reminders, and unfinished writes."""
import logging
import threading

from . import clock
from .agent import Agent
from .config import settings
from .priority import rank
from .tms import TMSClient, TMSError

log = logging.getLogger("worker")
FIRST_LOOK = 200


class Worker:
    def __init__(self, agent: Agent):
        self.agent, self.s = agent, agent.s
        self.stop = threading.Event()
        self.status = {"last_poll_ok": None, "last_poll_error": None, "seen": 0}
        self.busy = threading.Lock()

    def run_in_background(self) -> None:
        threading.Thread(target=self._every, args=(5, self.tick), daemon=True, name="tick").start()
        if settings.poll_enabled:
            threading.Thread(target=self._every, args=(settings.poll_interval_s, self.poll), daemon=True, name="poll").start()

    def _every(self, seconds: int, job) -> None:
        while not self.stop.is_set():
            try:
                job()
            except Exception:
                log.exception("%s failed", job.__name__)
            self.stop.wait(seconds)

    # ---- every few seconds

    def tick(self) -> None:
        self.retry_writes()
        self.resume_plans()
        self.chase_silence()

    def retry_writes(self) -> None:
        now = clock.ts()
        for row in self.s.pending_writes():
            if now - row["updated_at"] < min(300, 10 * 2 ** min(row["tries"], 5)):
                continue
            conv = self.s.conv(row["conversation_id"]) if row["conversation_id"] else None
            if conv and conv["state"].get("jobs"):
                self.agent.finish_saving(conv["id"])
            else:
                ship = self.s.shipment(row["shipment_id"])
                with self.s.lock("ship:" + ship["id"]):
                    live = self.s.live_write(ship["id"], row["action"])
                    if live and live["status"] == "pending":
                        self.s.send(live, ship, background=True)

    def resume_plans(self) -> None:
        """A confirmed plan with nothing in flight: the app stopped between two of its writes."""
        for row in self.s.db.all("SELECT id FROM conversations WHERE status IN ('saving', 'handoff', 'opted_out') AND state LIKE ? AND updated_at < ? AND NOT EXISTS "
                                 "(SELECT 1 FROM writes w WHERE w.shipment_id = conversations.shipment_id AND w.status = 'pending') LIMIT 20",
                                 ('%"jobs": [[%', clock.ts() - 60)):
            self.agent.finish_saving(row["id"])

    def quiet_hours(self) -> bool:
        h, a, b = clock.now().hour, settings.quiet_from, settings.quiet_to
        return (h >= a or h < b) if a > b else a <= h < b

    def chase_silence(self) -> None:
        now = clock.ts()
        self.agent.end_stale_calls()
        if not self.quiet_hours():
            # Our message was the last one, and it has been long enough.
            for row in self.s.db.all(
                    "SELECT id FROM conversations WHERE status = 'active' AND mode = 'agent' AND reminded_at IS NULL AND last_out_at < ? "
                    "AND (last_in_at IS NULL OR last_in_at <= last_out_at) LIMIT 50", (now - settings.reminder_after_min * 60,)):
                self.agent.remind(row["id"])
        if self.quiet_hours():
            return  # no reminders and no phone calls at night
        for row in self.s.db.all(
                "SELECT id FROM conversations WHERE status = 'active' AND mode = 'agent' AND reminded_at < ? "
                "AND (last_in_at IS NULL OR last_in_at < ?) LIMIT 50",
                (now - settings.handoff_after_min * 60, now - settings.handoff_after_min * 60)):
            self.agent.give_up(row["id"])

    # ---- every few minutes. The webhook is faster, but it drops events, so we always poll too.

    def poll(self) -> None:
        with self.busy:
            try:
                tenant = self.s.main_tenant()
                if not tenant:
                    tenant = self.s.tenant(TMSClient.create_tenant("ndr-rescue-pilot", health=self.s.health), "main")
                self.register_webhook(tenant["id"])
                known = {r["ndr_id"]: r for r in self.s.db.all("SELECT id, ndr_id, tms_status FROM shipments WHERE tenant_id = ?", (tenant["id"],))}
                seen, count = set(), 0
                for ndr in self.s.client(tenant["id"]).iter_ndrs():
                    ndr_id = str(ndr.get("ndr_id") or ndr.get("id") or ndr["awb"])
                    seen.add(ndr_id)
                    if ndr_id not in known or known[ndr_id]["tms_status"] != str(ndr.get("status") or "open"):
                        self.s.save_ndr(tenant["id"], ndr)
                    count += 1
                    if count % 50 == 0:
                        self.status["seen"] = max(self.status["seen"], count)
                    if count == FIRST_LOOK and not known:
                        self.contact_new(tenant["id"], at_most=10)  # a fresh start should not wait for all 40 pages
                # Gone from the open list means someone closed it, so we must not start a chat about it.
                for ndr_id, row in known.items():
                    if ndr_id not in seen and row["tms_status"].lower() == "open":
                        self.s.db.update("shipments", row["id"], tms_status="closed")
                self.status.update(last_poll_ok=clock.ts(), last_poll_error=None, seen=count)
            except TMSError as exc:
                self.status["last_poll_error"] = str(exc)
                log.warning("poll stopped early: %s", exc)
            tenant = self.s.main_tenant()
            if tenant:
                self.contact_new(tenant["id"])

    def register_webhook(self, tenant_id: str) -> None:
        if not (settings.public_url and settings.webhook_token) or self.status.get("webhook"):
            return
        try:
            self.s.client(tenant_id).register_webhook(f"{settings.public_url}/webhooks/tms?token={settings.webhook_token}")
            self.status["webhook"] = True
        except TMSError as exc:  # polling covers us without it
            log.warning("webhook not registered: %s", exc)

    def contact_new(self, tenant_id: str, at_most: int | None = None) -> None:
        """Highest rescue priority first (priority.py), and between equals the newest failure."""
        started = self.s.db.one("SELECT COUNT(*) AS n FROM conversations WHERE tenant_id = ? AND source = 'live'", (tenant_id,))["n"]
        waiting = self.s.db.one("SELECT COUNT(*) AS n FROM conversations WHERE tenant_id = ? AND source = 'live' AND status IN ('active', 'saving')", (tenant_id,))["n"]
        room = settings.max_open_chats - waiting
        if settings.auto_contact_limit:  # a total, for demos. 0 means no total
            room = min(room, settings.auto_contact_limit - started)
        if at_most is not None:
            room = min(room, at_most)
        if room <= 0:
            return
        fresh = self.s.db.all(
                "SELECT s.* FROM shipments s LEFT JOIN conversations c ON c.shipment_id = s.id "
                "WHERE s.tenant_id = ? AND c.id IS NULL AND lower(s.tms_status) = 'open'", (tenant_id,))
        for ship in rank(self.s.db, tenant_id, fresh)[:room]:
            self.agent.start(ship, "live")
