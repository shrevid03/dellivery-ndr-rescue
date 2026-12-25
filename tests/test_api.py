import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import create_app
from tests.conftest import World


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(settings, "eval_hooks", True)
    monkeypatch.setattr(settings, "console_password", "")
    w = World()
    w.tms.add("AWB1")
    w.http = TestClient(create_app(w.s, background=False))
    return w


def start(web, awb="AWB1"):
    return web.http.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": "grader"})


def test_hooks_follow_the_contract(web):
    r = start(web).json()
    assert set(r) == {"conversation_id", "messages"} and set(r["messages"][0]) == {"text"}
    url = f"/api/eval/conversations/{r['conversation_id']}/messages"
    assert "Tuesday, 22 Dec" in web.http.post(url, json={"text": "tomorrow evening"}).json()["messages"][0]["text"]
    assert web.http.post(url, json={"text": "yes"}).json()["messages"]
    assert len(web.tms.ships["AWB1"]["reattempts"]) == 1


def test_hooks_with_a_tms_that_loses_responses(web):
    web.tms.p_lost, web.tms.p_500 = 0.6, 0.2
    url = f"/api/eval/conversations/{start(web).json()['conversation_id']}/messages"
    web.http.post(url, json={"text": "tomorrow evening"})
    web.http.post(url, json={"text": "yes"})
    assert len(web.tms.ships["AWB1"]["reattempts"]) == 1


def test_stop_on_one_test_shipment_does_not_silence_the_next(web):
    """The sandbox gives every test NDR the same phone, so graders' shipments must not share an opt-out."""
    web.tms.add("T1", phone="9811111111")
    web.tms.add("T2", phone="9811111111")
    url = f"/api/eval/conversations/{start(web, 'T1').json()['conversation_id']}/messages"
    assert web.http.post(url, json={"text": "STOP"}).json()["messages"]
    assert web.http.post(url, json={"text": "tomorrow evening"}).json()["messages"] == []
    assert start(web, "T1").json()["messages"] == []
    assert start(web, "T2").json()["messages"]
    assert web.tms.ships["T1"]["opt_outs"] == 1 and web.tms.ships["T2"]["opt_outs"] == 0


def test_hook_errors(web, monkeypatch):
    assert start(web, "NOPE").status_code == 404
    assert web.http.post("/api/eval/conversations/x/messages", json={"text": "hi"}).status_code == 404
    monkeypatch.setattr(settings, "eval_hooks", False)
    assert start(web).status_code == 404


def test_desk_can_take_over_reply_and_book(web):
    cid = start(web).json()["conversation_id"]
    base = f"/api/console/conversations/{cid}"
    assert web.http.post(base + "/send", json={"text": "hi"}).status_code == 409
    web.http.post(base + "/takeover")
    assert web.http.post(base + "/send", json={"text": "Hi, Fatima here"}).status_code == 200
    body = {"action": "reattempt", "payload": {"date": "2026-12-22", "slot": "morning"}}
    assert web.http.post(base + "/action", json=body).json() == {"result": "done"}
    assert web.http.post(base + "/action", json=body).json() == {"result": "done"}
    body["payload"]["slot"] = "evening"
    assert web.http.post(base + "/action", json=body).status_code == 409
    assert len(web.tms.ships["AWB1"]["reattempts"]) == 1
    m = web.http.get("/api/console/metrics").json()
    assert (m["contacted"], m["rescued"], m["rescued_pct"]) == (1, 1, 100.0)


def test_a_yes_after_the_desk_hands_back_gets_an_answer(web):
    cid = start(web).json()["conversation_id"]
    url = f"/api/eval/conversations/{cid}/messages"
    web.http.post(url, json={"text": "tomorrow evening"})
    web.http.post(f"/api/console/conversations/{cid}/takeover")
    web.http.post(f"/api/console/conversations/{cid}/handback")
    assert web.http.post(url, json={"text": "yes"}).json()["messages"]
    assert web.tms.ships["AWB1"]["reattempts"] == []
    web.http.post(url, json={"text": "tomorrow evening"})
    web.http.post(url, json={"text": "yes"})
    assert len(web.tms.ships["AWB1"]["reattempts"]) == 1


def test_console_needs_a_password_when_one_is_set(web, monkeypatch):
    monkeypatch.setattr(settings, "console_password", "s3cret")
    assert web.http.get("/api/console/metrics").status_code == 401
    assert web.http.post("/api/console/login", json={"password": "no"}).status_code == 401
    web.http.post("/api/console/login", json={"password": "s3cret"})
    assert web.http.get("/api/console/metrics").status_code == 200


def test_chat_page_api(web):
    cid = start(web).json()["conversation_id"]
    token = web.s.conv(cid)["token"]
    assert len(web.http.post(f"/api/chat/{token}", json={"text": "tomorrow evening"}).json()["messages"]) == 3
    assert web.http.get("/api/chat/wrong").status_code == 404


def test_webhook_needs_its_token(web, monkeypatch):
    monkeypatch.setattr(settings, "webhook_token", "t")
    assert web.http.post("/webhooks/tms?token=x", json={"awb": "AWB1"}).status_code == 403
    web.s.tenant("key", "main")
    monkeypatch.setattr(settings, "tms_api_key", "key")
    assert web.http.post("/webhooks/tms?token=t", json={"event": "ndr.created", "data": {"awb": "AWB1"}}).status_code == 200
    assert web.http.get("/api/console/conversations").json()["conversations"][0]["awb"] == "AWB1"


def test_linked_failures_show_nearby_bookings(web):
    for awb, pin in (("NEAR1", "400013"), ("NEAR2", "400014"), ("FAR", "400058")):
        web.tms.add(awb, name=f"Cust {awb}")
        web.tms.ndrs[awb]["address"]["pincode"] = pin
    ids = {awb: start(web, awb).json()["conversation_id"] for awb in ("AWB1", "NEAR1", "NEAR2", "FAR")}
    for text in ("tomorrow evening", "yes"):
        web.http.post(f"/api/eval/conversations/{ids['NEAR2']}/messages", json={"text": text})
    got = web.http.get(f"/api/console/conversations/{ids['AWB1']}/links").json()
    assert [r["awb"] for r in got["one_step"]] == ["NEAR1"] and [r["awb"] for r in got["two_steps"]] == ["NEAR2"]
    assert got["runs"] == [{"date": "2026-12-22", "slot": "evening", "count": 1}]
    assert "phone_hash" not in str(got)


def test_desk_brief_says_why_what_and_next(web):
    cid = start(web).json()["conversation_id"]
    web.http.post(f"/api/eval/conversations/{cid}/messages", json={"text": "tomorrow evening, but I want to talk to a person first"})
    web.http.post(f"/api/eval/conversations/{cid}/messages", json={"text": "call me on 9123456780"})
    c = web.http.get(f"/api/console/conversations/{cid}").json()["conversation"]
    assert c["status"] == "handoff"
    assert (c["brief"]["day"], c["brief"]["slot"], c["brief"]["last"]) == ("2026-12-22", "evening", "call me on 9123456780")
    assert "9123456780" not in str(c["brief"]["alt_phone"]) and c["brief"]["next"]


def test_waiting_customers_come_first(web):
    for awb in ("Q1", "Q2", "Q3"):
        web.tms.add(awb)
    ids = [start(web, a).json()["conversation_id"] for a in ("Q1", "Q2", "Q3")]
    web.http.post(f"/api/eval/conversations/{ids[0]}/messages", json={"text": "I want to talk to a human"})
    web.http.post(f"/api/eval/conversations/{ids[2]}/messages", json={"text": "tomorrow evening"})
    assert web.http.get("/api/console/conversations").json()["conversations"][0]["id"] == ids[0]
