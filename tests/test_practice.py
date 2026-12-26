"""Practice chats run the real agent, and must never touch anything outside their own room."""
import pytest

from app import practice
from tests.test_api import start, web  # noqa: F401

TABLES = ("tenants", "shipments", "conversations", "messages", "events", "writes", "optouts")


def new(web, reason="CUSTOMER_NOT_REACHABLE", lang="en", **kw):  # noqa: F811
    r = web.http.post("/api/console/practice", json={"reason": reason, "lang": lang, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def post(web, room, what, **body):  # noqa: F811
    return web.http.post(f"/api/console/practice/{room['id']}/{what}", json=body)


def say(web, room, *turns):  # noqa: F811
    for turn in turns:
        d = post(web, room, "say", text=turn).json()
    return d


def test_nothing_leaves_the_room(web):  # noqa: F811
    cid = start(web).json()["conversation_id"]
    count = lambda: {t: web.s.db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in TABLES}  # noqa: E731
    before, calls, metrics = count(), len(web.tms.calls), web.http.get("/api/console/metrics").json()
    room = new(web)
    d = say(web, room, "tomorrow evening", "yes")
    post(web, room, "fault", fault="all_down")
    post(web, room, "retry")
    say(web, new(web), "STOP")
    assert d["writes"][0]["status"] == "done"
    assert count() == before and len(web.tms.calls) == calls and web.http.get("/api/console/metrics").json() == metrics
    assert web.http.get("/api/console/conversations/" + d["conversation"]["id"]).status_code == 404
    assert web.http.post(f"/api/eval/conversations/{d['conversation']['id']}/messages", json={"text": "hi"}).status_code == 404
    assert web.http.get(f"/api/console/practice/{cid}").status_code == 404
    assert "tms_api_key" not in str(d) and "token" not in d["conversation"]


def test_a_practice_room_cannot_open_a_network_connection(web, monkeypatch):  # noqa: F811
    import httpx
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda *a: pytest.fail("a practice chat used the network"))
    assert say(web, new(web), "tomorrow evening", "yes")["writes"][0]["status"] == "done"


def test_two_visitors_do_not_share_anything(web):  # noqa: F811
    a, b = new(web, name="Asha"), new(web, name="Ravi", lang="ta")
    say(web, a, "STOP")
    d = say(web, b, "நாளை மாலை", "ஆம்")
    assert not d["closed"] and d["writes"][0]["status"] == "done" and d["shipment"]["name"] == "Ravi"
    assert web.http.get(f"/api/console/practice/{a['id']}").json()["closed"]


@pytest.mark.parametrize("reason", practice.REASONS)
@pytest.mark.parametrize("lang", practice.LANGS)
def test_every_reason_and_language_opens(web, reason, lang):  # noqa: F811
    d = new(web, reason, lang)
    assert d["shipment"]["reason"] == reason and d["conversation"]["lang"] == lang and d["messages"][0]["sender"] == "agent"


def test_writes_down_then_back(web):  # noqa: F811
    room = new(web)
    assert post(web, room, "fault", fault="writes_down").json()["fault"] == "writes_down"
    d = say(web, room, "tomorrow evening", "yes")
    assert d["writes"][0]["status"] == "pending" and not any(d["matches"].values()) and "booked" not in d["messages"][-1]["text"]
    assert {c["answer"] for c in d["calls"] if c["method"] == "POST"} == {"500"}
    post(web, room, "fault", fault="none")
    d = post(web, room, "retry").json()
    assert d["writes"][0]["status"] == "done" and all(d["matches"].values()) and "booked" in d["messages"][-1]["text"]
    assert len({c["key"] for c in d["calls"] if c["method"] == "POST"}) == 1


def test_a_lost_reply_does_not_book_twice(web):  # noqa: F811
    room = new(web)
    post(web, room, "fault", fault="lost_reply")
    d = say(web, room, "tomorrow evening", "yes")
    posts = [c for c in d["calls"] if c["method"] == "POST"]
    assert len(posts) == 2 and posts[0]["key"] == posts[1]["key"] and d["writes"][0]["status"] == "done" and all(d["matches"].values())


def test_a_custom_refusal_goes_to_a_person(web):  # noqa: F811
    room = new(web)
    post(web, room, "fault", fault="custom", status=422, message="Hub closed for stock taking")
    d = say(web, room, "tomorrow evening", "yes")
    assert d["writes"][0]["status"] == "rejected" and "Hub closed" in d["writes"][0]["error"]
    assert d["conversation"]["status"] == "handoff" and "booked" not in d["messages"][-1]["text"]


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 429, 503])
def test_no_custom_answer_breaks_the_agent_or_books_falsely(web, status):  # noqa: F811
    room = new(web)
    post(web, room, "fault", fault="custom", status=status)
    d = say(web, room, "tomorrow evening", "yes")
    assert d["writes"][0]["status"] in ("pending", "rejected") and not any(d["matches"].values())


def test_limits_and_bad_input(web, monkeypatch):  # noqa: F811
    assert web.http.post("/api/console/practice", json={"reason": "NOPE", "lang": "en"}).status_code == 422
    room = new(web)
    assert post(web, room, "fault", fault="custom", status=200).status_code == 422
    assert post(web, {"id": "nope"}, "say", text="hi").status_code == 404
    monkeypatch.setattr(practice, "MAX_TURNS", 1)
    say(web, room, "hello")
    assert post(web, room, "say", text="hello").status_code == 429
    monkeypatch.setattr(practice, "MAX_ROOMS", 2)
    new(web), new(web)
    assert web.http.get(f"/api/console/practice/{room['id']}").status_code == 404
    monkeypatch.setattr(practice, "MAX_NEW_PER_MIN", 1)
    assert web.http.post("/api/console/practice", json={"reason": "ADDRESS_ISSUE", "lang": "en"}).status_code == 429


def test_practice_needs_the_console_password_when_there_is_one(web, monkeypatch):  # noqa: F811
    from app.config import settings
    monkeypatch.setattr(settings, "console_password", "secret")
    assert web.http.post("/api/console/practice", json={"reason": "ADDRESS_ISSUE", "lang": "en"}).status_code == 401
