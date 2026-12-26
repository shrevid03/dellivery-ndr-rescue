from datetime import timedelta

from fastapi.testclient import TestClient

from app import clock
from app.main import create_app
from app.priority import rank, score
from app.worker import Worker


def ship(**kw):
    return {"attempt_no": 1, "attempted_at": clock.now().isoformat(), "reason": "CUSTOMER_NOT_REACHABLE", "cod_amount": 0, "pincode": "560038", **kw}


def ago(hours):
    return (clock.now() - timedelta(hours=hours)).isoformat()


def test_the_score_is_the_sum_of_its_reasons_and_stays_in_range():
    best = score(ship(attempt_no=3, reason="COD_NOT_READY", cod_amount=5000), booked_nearby=2)
    worst = score(ship(attempted_at=ago(500), reason="CUSTOMER_REFUSED"))
    assert best["score"] == 100 and worst["score"] == 15
    for s in (best, worst):
        assert s["score"] == sum(p["points"] for p in s["parts"]) and all(0 <= p["points"] <= p["of"] and p["why"] for p in s["parts"])
        assert sum(p["of"] for p in s["parts"]) == 100


def test_each_factor_moves_the_score_the_right_way():
    base = score(ship(attempted_at=ago(10)))["score"]
    assert score(ship(attempted_at=ago(10), attempt_no=3))["score"] > score(ship(attempted_at=ago(10), attempt_no=2))["score"] > base
    assert score(ship(attempted_at=ago(0.2)))["score"] > base > score(ship(attempted_at=ago(100)))["score"]
    assert score(ship(attempted_at=ago(10), cod_amount=2500))["score"] > base
    assert score(ship(attempted_at=ago(10), reason="CUSTOMER_REFUSED"))["score"] < base
    assert score(ship(attempted_at=ago(10)), booked_nearby=1)["score"] > base


def test_odd_data_never_breaks_it():
    for bad in ("", None, "yesterday"):
        assert score(ship(attempted_at=bad, reason="SOMETHING_NEW", cod_amount=None, attempt_no=None))["score"] >= 0
    assert score(ship(attempted_at="2026-12-21T04:30:00Z"))["parts"][1]["points"] == 30


def test_the_highest_priority_is_contacted_first_and_ties_go_to_the_newest(world):
    a, b, c = ship(id="a", attempted_at=ago(3)), ship(id="b", attempted_at=ago(2)), ship(id="c", attempted_at=ago(4), attempt_no=3)
    assert [s["id"] for s in rank(world.s.db, world.tenant["id"], [a, b, c])] == ["c", "b", "a"]
    for awb, n in (("LOW", 1), ("HIGH", 3)):
        world.tms.add(awb, phone="98" + str(n) * 8)
        ndr = world.tms.ndrs[awb]
        world.s.save_ndr(world.tenant["id"], {**ndr, "attempt_no": n})
    Worker(world.agent).contact_new(world.tenant["id"], at_most=1)
    rows = world.s.db.all("SELECT s.awb FROM conversations c JOIN shipments s ON s.id = c.shipment_id")
    assert [r["awb"] for r in rows] == ["HIGH"]


def test_a_high_priority_never_overrides_an_opt_out(world):
    world.tms.add("A", phone="9811111111")
    world.chat(awb="A")
    world.agent.receive(world.cid, "STOP")
    world.tms.add("B", phone="9811111111")
    world.s.save_ndr(world.tenant["id"], {**world.tms.ndrs["B"], "attempt_no": 3, "cod_amount": 9000})
    Worker(world.agent).contact_new(world.tenant["id"])
    sent = world.s.db.one("SELECT COUNT(*) AS n FROM messages m JOIN conversations c ON c.id = m.conversation_id JOIN shipments s ON s.id = c.shipment_id WHERE s.awb = 'B'")
    assert sent["n"] == 0


def test_the_console_shows_the_score_and_why(world):
    world.chat()
    web = TestClient(create_app(world.s, background=False))
    row = web.get("/api/console/conversations").json()["conversations"][0]
    detail = web.get(f"/api/console/conversations/{world.cid}").json()["priority"]
    assert row["priority"] == detail["score"] and len(detail["parts"]) == 5 and "tenant_id" not in row
