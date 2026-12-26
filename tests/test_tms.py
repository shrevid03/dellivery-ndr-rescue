from datetime import timedelta

import httpx
import pytest

from app import clock
from app.tms import RateLimiter, TMSClient, TMSRejected, TMSUnavailable
from tests.mock_tms import MockTMS

SLOT = {"date": "2026-12-22", "slot": "evening", "note": ""}


def test_reads_every_page():
    tms = MockTMS()
    for i in range(123):
        tms.add(f"A{i}")
    assert len(list(tms.client_factory("k").iter_ndrs())) == 123
    assert len([c for c in tms.calls if c[1] == "/v1/ndr"]) == 3


def test_retries_500_then_works():
    tms = MockTMS()
    tms.add("A")
    tms.fail_next = 4
    tms.client_factory("k").write("reattempt", "A", SLOT, "key-1")
    assert len(tms.ships["A"]["reattempts"]) == 1


def test_lost_response_books_once():
    tms = MockTMS()
    tms.add("A")
    tms.lose_next = 3
    tms.client_factory("k").write("reattempt", "A", SLOT, "key-1")
    assert len(tms.ships["A"]["reattempts"]) == 1


def test_lost_response_when_the_tms_does_not_replay_keys():
    """If the retry comes back as "already scheduled", the shipment is checked and our write is found."""
    tms = MockTMS(dedupe=False)
    tms.add("A")
    tms.lose_next = 1
    assert tms.client_factory("k").write("reattempt", "A", SLOT, "key-1") == {"reconciled": True}
    assert len(tms.ships["A"]["reattempts"]) == 1


def test_a_clean_refusal_is_not_retried():
    tms = MockTMS()
    tms.add("A")
    with pytest.raises(TMSRejected) as err:
        tms.client_factory("k").write("reattempt", "A", {**SLOT, "date": "2026-12-27"}, "key-1")
    assert err.value.status == 422
    assert len(tms.calls) == 1


def test_gives_up_within_its_time_budget():
    tms = MockTMS(p_500=1.0)
    with pytest.raises(TMSUnavailable):
        tms.client_factory("k").shipment("A")
    assert 20 < tms.t <= 41


def test_waits_as_long_as_retry_after_says():
    tms, waits = MockTMS(), []
    replies = [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json={"ok": 1})]
    client = TMSClient("k", base_url="http://t", transport=httpx.MockTransport(lambda r: replies.pop(0)),
                       sleep=lambda s: (waits.append(s), tms.sleep(s)), monotonic=lambda: tms.t, limiter=RateLimiter(100, monotonic=lambda: tms.t))
    client.shipment("A")
    assert sum(waits) == pytest.approx(7, abs=0.1)


def test_never_more_than_the_limit_in_any_minute():
    tms, stamps = MockTMS(), []
    tms.add("A")
    tms.client_per_min = 28
    client = tms.client_factory("k")
    real = tms.route
    tms.route = lambda *a: (stamps.append(tms.t), real(*a))[1]
    for _ in range(100):
        client.request("GET", "/v1/shipments/A", budget_s=1000)
    assert all(sum(s <= x < s + 60 for x in stamps) <= 28 for s in stamps)


def test_polling_leaves_room_for_customers():
    t = [0.0]
    limiter = RateLimiter(28, reserve=10, monotonic=lambda: t[0])
    assert sum(limiter.wait_needed(background=True) == 0 for _ in range(28)) == 18
    assert sum(limiter.wait_needed(background=False) == 0 for _ in range(28)) == 10


def test_a_next_page_that_does_not_advance_stops():
    client = TMSClient("k", base_url="http://t", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"data": [{"awb": "A"}], "next_page": 1})), limiter=RateLimiter(100))
    assert len(list(client.iter_ndrs())) == 1


def test_a_full_rate_limit_window_is_waited_out():
    tms = MockTMS()
    tms.add("A")
    tms.client_per_min = 5
    client = tms.client_factory("k")
    for _ in range(5):
        client.shipment("A")
    client.write("reattempt", "A", SLOT, "key-1", budget_s=5)
    assert len(tms.ships["A"]["reattempts"]) == 1 and tms.t >= 60


@pytest.mark.parametrize("action, payload", [
    ("reattempt", SLOT), ("address", {"line1": "12 MG Road", "landmark": "", "city": "Mumbai", "pincode": "400021"}),
    ("prepaid", {"mode": "prepaid"}), ("rto", {"reason": "refused"}), ("opt_out", {})])
def test_landed_is_true_only_after_the_write(action, payload):
    tms = MockTMS()
    tms.add("A")
    client = tms.client_factory("k")
    assert client.landed(action, "A", payload) is False
    client.write(action, "A", payload, "key-1")
    assert client.landed(action, "A", payload) is True


def test_an_older_slot_in_the_timeline_does_not_count_as_landed():
    tms = MockTMS()
    tms.add("A")
    client = tms.client_factory("k")
    client.write("reattempt", "A", SLOT, "key-1")
    client.write("reattempt", "A", {**SLOT, "slot": "morning"}, "key-2")
    assert client.landed("reattempt", "A", SLOT) is False


def test_reads_and_writes_have_separate_health():
    """On 26 Dec the sandbox answered reads while every write failed. One light for both would have hidden that."""
    tms = MockTMS()
    tms.add("A")
    client = tms.client_factory("k")
    assert {k: v["state"] for k, v in client.health.report().items()} == {"reads": "unknown", "writes": "unknown", "setup": "unknown"}
    ok = tms.handle
    client.http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(lambda r: httpx.Response(500) if r.method == "POST" else ok(r)))
    client.shipment("A")
    with pytest.raises(TMSUnavailable):
        client.write("reattempt", "A", SLOT, "key-1")
    seen = client.health.report()
    assert seen["reads"]["state"] == "ok" and seen["writes"]["state"] == "failing" and "500" in seen["writes"]["error"]
    clock.freeze(clock.now() + timedelta(hours=1))
    assert client.health.report()["reads"]["state"] == "stale"
    client.http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(ok))
    client.write("reattempt", "A", SLOT, "key-1")
    assert client.health.report()["writes"]["state"] == "ok"
    with pytest.raises(TMSRejected):
        client.write("reattempt", "A", {**SLOT, "date": "2026-12-27"}, "key-2")
    assert client.health.report()["writes"]["state"] == "ok"  # a clear no is an answer


def test_our_own_rate_limit_is_not_a_tms_failure():
    tms = MockTMS()
    client = tms.client_factory("k")
    client.limiter.blocked_until = 1000
    with pytest.raises(TMSUnavailable):
        client.shipment("A")
    assert client.health.report()["reads"]["state"] == "unknown"


def test_setting_the_app_up_does_not_make_writes_look_healthy():
    """After every restart the app makes a tenant and a webhook. Neither shows that a booking works."""
    tms = MockTMS()
    client = tms.client_factory("k")
    client.http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(lambda r: httpx.Response(201, json={})))
    client.register_webhook("https://app/hook")
    states = {k: v["state"] for k, v in client.health.report().items()}
    assert states == {"reads": "unknown", "writes": "unknown", "setup": "ok"}
    client.http = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with pytest.raises(TMSUnavailable):
        client.register_webhook("https://app/hook")
    assert client.health.report()["setup"]["state"] == "failing"


@pytest.mark.parametrize("status", [401, 403])
def test_our_own_refused_key_is_a_failure_but_a_visitors_is_not(status):
    from app.db import DB
    from app.service import Service
    tms = MockTMS()
    s = Service(DB("sqlite:///:memory:"), tms.client_factory)
    refuse = httpx.Client(base_url="http://tms", transport=httpx.MockTransport(lambda r: httpx.Response(status, json={"error": "bad key"})))
    for kind, state in (("eval", "unknown"), ("main", "failing")):
        client = s.client(s.tenant(kind + "-key", kind)["id"])
        client.http = refuse
        with pytest.raises(TMSRejected):
            client.shipment("A")
        assert s.health.report()["reads"]["state"] == state, kind
