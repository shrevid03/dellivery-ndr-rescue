"""Conversations, the timeline and the write ledger. Everything that touches the database."""
import hashlib
import json
import logging
import secrets
import threading
import uuid

from . import clock
from .config import settings
from .db import DB
from .masking import phone_hash
from .tms import Health, TMSClient, TMSRejected, TMSUnavailable

log = logging.getLogger("service")
OPEN = ("active", "handoff", "saving")


class Service:
    def __init__(self, db: DB, client_factory=TMSClient):
        self.db = db
        self.client_factory = client_factory
        self.health = Health()
        self._clients: dict[str, TMSClient] = {}
        self._locks: dict[str, threading.RLock] = {}
        self._guard = threading.Lock()

    # ---- plumbing

    def lock(self, name: str) -> threading.RLock:
        with self._guard:
            return self._locks.setdefault(name, threading.RLock())

    def tenant(self, api_key: str, kind: str) -> dict:
        tid = hashlib.sha256(api_key.encode()).hexdigest()[:16]
        self.db.insert("tenants", {"id": tid, "kind": kind, "api_key": api_key, "created_at": clock.ts()}, ignore=True)
        return self.db.one("SELECT * FROM tenants WHERE id = ?", (tid,))

    def main_tenant(self) -> dict | None:
        if settings.tms_api_key:
            return self.tenant(settings.tms_api_key, "main")
        return self.db.one("SELECT * FROM tenants WHERE kind = 'main' ORDER BY created_at LIMIT 1")

    def client(self, tenant_id: str) -> TMSClient:
        with self._guard:
            if tenant_id not in self._clients:
                row = self.db.one("SELECT api_key, kind FROM tenants WHERE id = ?", (tenant_id,))
                self._clients[tenant_id] = self.client_factory(row["api_key"])
                self._clients[tenant_id].health, self._clients[tenant_id].own_key = self.health, row["kind"] == "main"
            return self._clients[tenant_id]

    def event(self, ship: dict, kind: str, conv_id: str | None = None, **detail) -> None:
        self.db.insert("events", {"tenant_id": ship["tenant_id"], "shipment_id": ship["id"], "conversation_id": conv_id,
                                  "kind": kind, "detail": json.dumps(detail, ensure_ascii=False), "created_at": clock.ts()})

    # ---- shipments

    def save_ndr(self, tenant_id: str, ndr: dict) -> dict:
        cust, addr = ndr.get("customer") or {}, ndr.get("address") or {}
        items = ndr.get("items") or []
        ndr_id = str(ndr.get("ndr_id") or ndr.get("id") or ndr["awb"])
        sid = hashlib.sha256(f"{tenant_id}:{ndr_id}".encode()).hexdigest()[:20]
        added = self.db.insert("shipments", {
            "id": sid, "tenant_id": tenant_id, "awb": str(ndr["awb"]), "ndr_id": ndr_id, "brand": ndr.get("brand") or "your brand",
            "reason": ndr.get("reason_code") or "CUSTOMER_NOT_REACHABLE", "remark": ndr.get("courier_remark") or "",
            "attempt_no": ndr.get("attempt_no") or 1, "attempted_at": ndr.get("attempted_at") or "",
            "name": cust.get("name") or "", "phone": cust.get("phone") or "", "phone_hash": phone_hash(cust.get("phone")),
            "lang": cust.get("preferred_language"), "line1": addr.get("line1") or "", "landmark": addr.get("landmark") or "",
            "city": addr.get("city") or "", "pincode": str(addr.get("pincode") or ""), "cod_amount": ndr.get("cod_amount") or 0,
            "item": (items[0].get("name") if items and isinstance(items[0], dict) else "") or "parcel",
            "tms_status": str(ndr.get("status") or "open"), "seen_at": clock.ts()}, ignore=True)
        ship = self.db.one("SELECT * FROM shipments WHERE id = ?", (sid,))
        if added:
            self.event(ship, "ndr_received", reason=ship["reason"], remark=ship["remark"], attempt=ship["attempt_no"],
                       attempted_at=ship["attempted_at"])
        elif ndr.get("status") and str(ndr["status"]) != ship["tms_status"]:
            self.db.update("shipments", sid, tms_status=str(ndr["status"]))
        return ship

    def shipment(self, sid: str) -> dict:
        return self.db.one("SELECT * FROM shipments WHERE id = ?", (sid,))

    # ---- opt-out

    def opt_out_key(self, ship: dict) -> str:
        """The phone, so STOP also covers later failures. Every NDR the sandbox makes for testing
        has the same phone, so under a test-hook key each shipment counts as its own customer."""
        kind = self.db.one("SELECT kind FROM tenants WHERE id = ?", (ship["tenant_id"],))
        return "shipment:" + ship["id"] if kind and kind["kind"] == "eval" else ship["phone_hash"]

    def is_opted_out(self, ship: dict) -> bool:
        key = self.opt_out_key(ship)
        return bool(key and self.db.one(
            "SELECT 1 AS x FROM optouts WHERE tenant_id = ? AND phone_hash = ?", (ship["tenant_id"], key)))

    def opt_out(self, conv: dict, ship: dict) -> None:
        # Our own block comes first, so a TMS outage can never lead to another message.
        key = self.opt_out_key(ship)
        if key:
            self.db.insert("optouts", {"tenant_id": ship["tenant_id"], "phone_hash": key,
                                       "created_at": clock.ts()}, ignore=True)
        self.set_conv(conv, status="opted_out", outcome="opt_out", resolved_at=clock.ts(), handoff_reason=None)
        # The same customer may have other parcels, each with its own chat. STOP covers those too.
        for row in self.db.all("SELECT id, shipment_id FROM conversations WHERE tenant_id = ? AND id <> ? AND status <> 'opted_out' AND shipment_id IN "
                               "(SELECT id FROM shipments WHERE tenant_id = ? AND phone_hash = ?)",
                               (ship["tenant_id"], conv["id"], ship["tenant_id"], ship["phone_hash"])) if key == ship["phone_hash"] else []:
            other = self.conv(row["id"])
            self.set_conv(other, status="opted_out", outcome=other["outcome"] or "opt_out", resolved_at=other["resolved_at"] or clock.ts(), handoff_reason=None)
            self.event(self.shipment(row["shipment_id"]), "opted_out_elsewhere", row["id"])
        self.event(ship, "opted_out", conv["id"])
        self.write(conv, ship, "opt_out", {})

    # ---- conversations

    def conv(self, cid: str) -> dict | None:
        row = self.db.one("SELECT * FROM conversations WHERE id = ?", (cid,))
        if row:
            row["state"] = json.loads(row["state"])
        return row

    def conv_for_shipment(self, sid: str) -> dict | None:
        row = self.db.one("SELECT id FROM conversations WHERE shipment_id = ?", (sid,))
        return self.conv(row["id"]) if row else None

    def create_conv(self, ship: dict, source: str, lang: str) -> dict:
        cid, now = uuid.uuid4().hex, clock.ts()
        self.db.insert("conversations", {
            "id": cid, "tenant_id": ship["tenant_id"], "shipment_id": ship["id"], "token": secrets.token_urlsafe(12),
            "source": source, "lang": lang, "mode": "agent", "status": "active", "state": "{}",
            "started_at": now, "updated_at": now})
        return self.conv(cid)

    def set_conv(self, conv: dict, **fields) -> None:
        conv.update(fields)
        row = {k: json.dumps(v, ensure_ascii=False, default=str) if k == "state" else v for k, v in fields.items()}
        self.db.update("conversations", conv["id"], **row, updated_at=clock.ts())

    def add_message(self, conv: dict, ship: dict, sender: str, text: str, last_word=False) -> bool:
        """Every message to a customer goes through here, so this is where an opt-out is enforced.
        Only the one reply that confirms the opt-out may pass (last_word). Returns False when blocked."""
        now = clock.ts()
        if sender != "customer" and not last_word and self.is_opted_out(ship):
            self.event(ship, "message_blocked", conv["id"], sender=sender)
            return False
        self.db.insert("messages", {"conversation_id": conv["id"], "sender": sender, "text": text, "created_at": now})
        if sender == "customer":
            fields = {"last_in_at": now}
            if not conv["first_reply_at"]:
                fields["first_reply_at"] = now
            self.set_conv(conv, **fields)
        else:
            self.set_conv(conv, last_out_at=now)
        self.event(ship, f"message_{sender}", conv["id"])
        return True

    def messages(self, cid: str) -> list[dict]:
        return self.db.all("SELECT id, sender, text, created_at FROM messages WHERE conversation_id = ? ORDER BY id", (cid,))

    def add_llm_use(self, conv: dict, tin: int, tout: int) -> None:
        self.db.run("UPDATE conversations SET llm_calls = llm_calls + 1, llm_in = llm_in + ?, llm_out = llm_out + ? WHERE id = ?",
                    (tin, tout, conv["id"]))

    # ---- writes
    #
    # A write is saved before it is sent. The unique index one_live_write allows a single
    # pending or done row per shipment and action, so a second re-attempt cannot exist here,
    # and a retry after a crash or a lost response always reuses the first Idempotency-Key.

    def live_write(self, sid: str, action: str) -> dict | None:
        row = self.db.one("SELECT * FROM writes WHERE shipment_id = ? AND action = ? AND status IN ('pending', 'done')", (sid, action))
        if row:
            row["payload"] = json.loads(row["payload"])
        return row

    def write(self, conv: dict | None, ship: dict, action: str, payload: dict) -> tuple[str, str]:
        """Returns (done | pending | rejected | conflict, detail)."""
        body = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        with self.lock("ship:" + ship["id"]):
            live = self.live_write(ship["id"], action)
            if live and live["payload"] != payload:
                return "conflict", "a different one is already saved"
            if live and live["status"] == "done":
                return "done", "already saved"
            if not live:
                key = "ndr-" + hashlib.sha256(f"{ship['tenant_id']}|{ship['ndr_id']}|{action}|{body}".encode()).hexdigest()[:40]
                old = self.db.one("SELECT id FROM writes WHERE idem_key = ?", (key,))
                if old:
                    self.db.update("writes", old["id"], status="pending", updated_at=clock.ts())
                else:
                    self.db.insert("writes", {"tenant_id": ship["tenant_id"], "shipment_id": ship["id"],
                                              "conversation_id": conv["id"] if conv else None, "action": action, "payload": body,
                                              "idem_key": key, "status": "pending", "created_at": clock.ts(), "updated_at": clock.ts()})
                live = self.live_write(ship["id"], action)
                self.event(ship, "write_requested", conv["id"] if conv else None, action=action, write=live["id"], **payload)
            return self.send(live, ship)

    def send(self, row: dict, ship: dict, background=False) -> tuple[str, str]:
        cid, action = row["conversation_id"], row["action"]
        try:
            res = self.client(ship["tenant_id"]).write(action, ship["awb"], row["payload"], row["idem_key"],
                                                       background=background, maybe_applied=row["tries"] > 0)
        except TMSRejected as exc:
            self.db.update("writes", row["id"], status="rejected", error=exc.message, tries=row["tries"] + 1, updated_at=clock.ts())
            self.event(ship, "write_rejected", cid, action=action, write=row["id"], status=exc.status, message=exc.message)
            return "rejected", exc.message
        except TMSUnavailable as exc:
            self.db.update("writes", row["id"], error=str(exc), tries=row["tries"] + 1, updated_at=clock.ts())
            self.event(ship, "write_waiting", cid, action=action, write=row["id"], message=str(exc))
            return "pending", str(exc)
        self.db.update("writes", row["id"], status="done", error=None, tries=row["tries"] + 1, updated_at=clock.ts())
        self.event(ship, "write_done", cid, action=action, write=row["id"], reconciled=bool(isinstance(res, dict) and res.get("reconciled")), **row["payload"])
        return "done", ""

    def pending_writes(self) -> list[dict]:
        rows = self.db.all("SELECT * FROM writes WHERE status = 'pending' ORDER BY id LIMIT 20")
        for r in rows:
            r["payload"] = json.loads(r["payload"])
        return rows
