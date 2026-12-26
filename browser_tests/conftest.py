"""A real browser on a real server. The agent is real too; the TMS is the stand-in from app/mock_tms.py.

  pip install -r requirements-browser.txt && playwright install chromium
  python -m pytest browser_tests            BROWSER_CHANNEL=chrome uses the Chrome that is already installed
"""
import os
import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from app.agent import Agent
from app.config import settings
from app.db import DB
from app.main import create_app
from app.mock_tms import MockTMS
from app.service import Service

LAPTOP, PHONE = {"width": 1440, "height": 900}, {"width": 390, "height": 844}


class Site:
    """The app on a free port, with four live chats, one demo chat and one that needs a person."""

    def __init__(self):
        self.tms = MockTMS()
        self.s = Service(DB("sqlite:///:memory:"), self.tms.client_factory)
        agent, tenant = Agent(self.s), self.s.tenant("browser-tests", "main")
        self.ids = {}
        for key, source, turns in (("booked", "live", ["day after tomorrow evening", "yes", "yes"]), ("open", "live", []), ("quiet", "live", []),
                                   ("person", "live", ["I want to talk to a person"]), ("demo", "demo", [])):
            ndr = self.tms.add("LIVE" + key.upper(), name=key.capitalize() + " Customer")
            conv, _ = agent.start(self.s.save_ndr(tenant["id"], ndr), source)
            self.ids[key] = conv["id"]
            for turn in turns:
                if self.s.conv(conv["id"])["status"] == "active":
                    agent.receive(conv["id"], turn)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.server = uvicorn.Server(uvicorn.Config(create_app(self.s, background=False), host="127.0.0.1", port=port, log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        while not self.server.started:
            time.sleep(0.02)

    def close(self):
        self.server.should_exit = True
        self.thread.join(5)


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr(settings, "eval_hooks", True)
    monkeypatch.setattr(settings, "console_password", "")
    monkeypatch.setattr(settings, "llm_provider", "none")
    s = Site()
    yield s
    s.close()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None)
        yield b
        b.close()


@pytest.fixture
def visit(browser, site):
    """visit('#impact') opens a page as a returning visitor. A script error on any page fails the test."""
    contexts, errors = [], []

    def go(where="", size=LAPTOP, met=True, **kw):
        ctx = browser.new_context(viewport=size, reduced_motion="reduce", timezone_id="Asia/Kolkata", **kw)
        contexts.append(ctx)
        ctx.set_default_timeout(8000)
        if met:
            ctx.add_init_script("localStorage.setItem('met', '1')")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{site.url}/{where}")
        return page

    yield go
    for ctx in contexts:
        ctx.close()
    assert not errors
