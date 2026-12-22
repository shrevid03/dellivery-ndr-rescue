import os
from datetime import datetime

import pytest

from app import clock
from app.agent import Agent
from app.db import DB
from app.service import Service
from tests.mock_tms import MockTMS


@pytest.fixture(autouse=True)
def monday_morning():
    clock.freeze(datetime(2026, 12, 21, 10, 0, tzinfo=clock.IST))
    yield
    clock.freeze(None)


def fresh_db() -> DB:
    """In-memory SQLite, or a wiped Postgres when TEST_DATABASE_URL is set."""
    global _pg
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        return DB("sqlite:///:memory:")
    _pg = _pg or DB(url)
    for table in ("tenants", "shipments", "conversations", "messages", "events", "writes", "optouts"):
        _pg.run(f"DELETE FROM {table}")
    return _pg


_pg = None


class World:
    """An agent, a TMS and a customer, wired together."""

    def __init__(self, **tms_options):
        self.tms = MockTMS(**tms_options)
        self.s = Service(fresh_db(), self.tms.client_factory)
        self.agent = Agent(self.s)
        self.tenant = self.s.tenant("key", "main")

    def chat(self, *turns, awb="AWB1", **ndr):
        if awb not in self.tms.ndrs:
            self.tms.add(awb, **ndr)
        ship = self.s.save_ndr(self.tenant["id"], self.tms.ndrs[awb])
        conv, first = self.agent.start(ship, "live")
        self.cid, self.log = conv["id"], [first]
        for turn in turns:
            self.log.append(self.agent.receive(self.cid, turn))
        return self.log[-1]

    def say(self, text):
        self.log.append(self.agent.receive(self.cid, text))
        return self.log[-1]

    @property
    def conv(self):
        return self.s.conv(self.cid)

    @property
    def ship(self):
        return self.tms.ships[self.s.shipment(self.conv["shipment_id"])["awb"]]


@pytest.fixture
def world():
    return World()


@pytest.fixture
def make_world():
    return World
