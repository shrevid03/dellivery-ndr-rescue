"""Practice chats: each visitor talks to the real agent in a room of their own.

A room has its own in-memory database and its own stand-in TMS. It holds no key and no address of the real
TMS, and it never sees the app's database, so nothing done here can reach a shared chat, the sandbox or a metric.
Rooms live in memory only: a restart, half an hour of silence or a crowd of newer visitors ends them.
"""
import json
import secrets
import threading
import time
from datetime import timedelta

import httpx

from . import clock
from .agent import Agent
from .db import DB
from .mock_tms import MockTMS
from .service import Service

REASONS = {
    "CUSTOMER_NOT_REACHABLE": "Phone switched off, no answer at door", "ADDRESS_ISSUE": "Pincode does not match the area",
    "FUTURE_DELIVERY_REQUESTED": "Asked to come later", "CUSTOMER_REFUSED": "Customer refused at the door", "COD_NOT_READY": "Customer did not have cash",
}
LANGS = ("en", "hinglish", "hi", "ta")
FAULTS = ("none", "writes_down", "all_down", "lost_reply", "custom")
MAX_ROOMS, IDLE_S, MAX_TURNS, MAX_NEW_PER_MIN, MAX_TURNS_PER_MIN = 40, 1800, 40, 30, 90


class Full(Exception):
    """A limit was reached. The text is for the visitor."""


class PracticeTMS(MockTMS):
    """The stand-in TMS, with the fault the visitor picked and a log of every call."""

    def __init__(self):
        super().__init__(seed=secrets.randbits(32))
        self.fault, self.status, self.message, self.log = "none", 422, "", []

    def set_fault(self, fault: str, status: int = 422, message: str = "") -> None:
        self.fault, self.status, self.message = fault, status, message
        self.lose_next = 1 if fault == "lost_reply" else 0

    def handle(self, req: httpx.Request) -> httpx.Response:
        write = req.method == "POST"
        row = {"at": clock.ts(), "method": req.method, "path": req.url.path, "key": (req.headers.get("Idempotency-Key") or "")[:16], "answer": "no reply, the connection dropped"}
        self.log = [*self.log[-59:], row]
        if self.fault == "all_down" or (self.fault == "writes_down" and write):
            res = httpx.Response(500, json={"error": "internal"})
        elif self.fault == "custom" and write:
            res = httpx.Response(self.status, json={"error": {"code": "CUSTOM", "message": self.message or "Set by the visitor"}})
        else:
            res = super().handle(req)
        row["answer"] = str(res.status_code)
        return res


class Room:
    def __init__(self, reason: str, lang: str, name: str):
        self.id, self.used, self.turns, self.lock = secrets.token_urlsafe(16), time.monotonic(), 0, threading.RLock()
        self.tms = PracticeTMS()
        self.s = Service(DB("sqlite:///:memory:"), self.tms.client_factory)
        self.agent = Agent(self.s)
        tenant = self.s.tenant("practice", "practice")
        ndr = self.tms.add("PRACTICE1", reason, REASONS[reason], lang, name=name, phone="9800000000")
        ndr["attempted_at"] = (clock.now() - timedelta(minutes=20)).isoformat()
        conv, _ = self.agent.start(self.s.save_ndr(tenant["id"], ndr), "practice")
        self.cid, self.tenant_id = conv["id"], tenant["id"]

    def say(self, text: str) -> None:
        if self.turns >= MAX_TURNS:
            raise Full(f"A practice chat ends after {MAX_TURNS} messages. Start a new one.")
        self.turns += 1
        self.agent.receive(self.cid, text)

    def retry(self) -> None:
        """What the background worker does every few seconds for the real chats."""
        for row in self.s.pending_writes():
            if self.s.conv(self.cid)["state"].get("jobs"):
                self.agent.finish_saving(self.cid)
            else:
                self.s.send(row, self.s.shipment(row["shipment_id"]), background=True)

    def matches(self) -> dict:
        """Compares with what the stand-in TMS really holds. It looks inside, so a fault cannot hide the truth."""
        held, client = self.tms.record("PRACTICE1"), self.s.client(self.tenant_id)
        return {str(r["id"]): client.shows(held, r["action"], json.loads(r["payload"])) for r in self.s.db.all("SELECT id, action, payload FROM writes")}


class Rooms:
    def __init__(self):
        self.rooms: dict[str, Room] = {}
        self.lock, self.made, self.said = threading.Lock(), [], []

    def open(self, reason: str, lang: str, name: str) -> Room:
        now = time.monotonic()
        with self.lock:
            self.made = [t for t in self.made if now - t < 60]
            if len(self.made) >= MAX_NEW_PER_MIN:
                raise Full("Many people are practising right now. Try again in a minute.")
            self.made.append(now)
        room = Room(reason, lang, name)
        with self.lock:
            for old in [r for r in self.rooms.values() if now - r.used > IDLE_S]:
                self.rooms.pop(old.id)
            while len(self.rooms) >= MAX_ROOMS:
                self.rooms.pop(min(self.rooms.values(), key=lambda r: r.used).id)
            self.rooms[room.id] = room
        return room

    def count_turn(self) -> None:
        """A reply the rules cannot read goes to the model, so all rooms together get a limit."""
        now = time.monotonic()
        with self.lock:
            self.said = [t for t in self.said if now - t < 60]
            if len(self.said) >= MAX_TURNS_PER_MIN:
                raise Full("Many people are practising right now. Try again in a minute.")
            self.said.append(now)

    def get(self, rid: str) -> Room | None:
        with self.lock:
            room = self.rooms.get(rid)
            if room:
                room.used = time.monotonic()
            return room
