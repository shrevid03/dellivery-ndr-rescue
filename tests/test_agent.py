import threading
from datetime import datetime

from app import clock
from app.texts import T


def text(replies):
    return " ".join(replies)


def test_nothing_is_written_before_a_yes(world):
    world.chat("tomorrow evening")
    assert world.ship["reattempts"] == []
    world.say("yes")
    assert [r["date"] for r in world.ship["reattempts"]] == ["2026-12-22"]


def test_each_reason_gets_its_own_opener(world):
    seen = set()
    for i, (reason, remark) in enumerate([("CUSTOMER_NOT_REACHABLE", ""), ("ADDRESS_ISSUE", "Pincode mismatch"), ("ADDRESS_ISSUE", "Could not locate, landmark needed"),
                                          ("ADDRESS_ISSUE", "house number missing"), ("CUSTOMER_REFUSED", "Refused at door"), ("CUSTOMER_REFUSED", "Customer says not ordered"),
                                          ("COD_NOT_READY", ""), ("FUTURE_DELIVERY_REQUESTED", "")]):
        seen.add(text(world.chat(awb=f"R{i}", reason=reason, remark=remark)))
    assert len(seen) == 8


def test_starting_twice_sends_one_opener(world):
    world.chat()
    world.chat()
    assert len(world.s.messages(world.cid)) == 1


def test_sunday_and_far_days_get_an_alternative(world):
    clock.freeze(datetime(2026, 12, 24, 10, 0, tzinfo=clock.IST))  # Thursday, so Sunday is in range
    reply = text(world.chat("Sunday evening please"))
    assert "Sunday" in reply and "Saturday, 26 Dec" in reply
    world.say("ok")
    world.say("yes")
    assert world.ship["reattempts"][0] == {"date": "2026-12-26", "slot": "evening", "note": "Confirmed by customer on chat"}


def test_tomorrow_on_a_saturday_is_never_booked(world):
    clock.freeze(datetime(2026, 12, 26, 10, 0, tzinfo=clock.IST))
    assert "Monday, 28 Dec" in text(world.chat("tomorrow morning"))
    world.say("yes")
    world.say("yes")
    assert world.ship["reattempts"][0]["date"] == "2026-12-28"


def test_a_slot_that_is_over_today_is_not_booked(world):
    clock.freeze(datetime(2026, 12, 21, 18, 0, tzinfo=clock.IST))
    assert "Tuesday, 22 Dec" in text(world.chat("today morning"))


def test_a_late_yes_does_not_book_a_past_slot(world):
    world.chat("today morning")
    clock.freeze(datetime(2026, 12, 21, 15, 0, tzinfo=clock.IST))
    world.say("yes")
    assert world.ship["reattempts"] == []


def test_unserved_pincode_is_never_written(world):
    reply = text(world.chat("14, MG Road, near City Mall, 999999", reason="ADDRESS_ISSUE"))
    assert "999999" in reply
    world.say("yes")
    assert world.ship["addresses"] == []


def test_two_yes_at_once_book_once(world):
    world.chat("tomorrow evening")
    threads = [threading.Thread(target=world.agent.receive, args=(world.cid, "yes")) for _ in range(6)]
    [x.start() for x in threads]
    [x.join() for x in threads]
    assert len(world.ship["reattempts"]) == 1
    assert len([c for c in world.tms.calls if c[1].endswith("/reattempt")]) == 1


def test_changing_a_booked_slot_goes_to_the_desk(world):
    world.chat("tomorrow evening", "yes", "make it wednesday morning")
    assert len(world.ship["reattempts"]) == 1
    assert world.conv["handoff_reason"] == "wants to change a booked re-attempt"


def test_outage_is_admitted_then_finished_later(make_world):
    w = make_world()
    w.chat("tomorrow evening")
    w.tms.p_500 = 1.0
    reply = text(w.say("yes"))
    assert reply == T["saving"]["en"] and w.conv["status"] == "saving"
    w.tms.p_500 = 0.0
    w.agent.finish_saving(w.cid)
    w.agent.finish_saving(w.cid)
    assert w.conv["status"] == "resolved" and len(w.ship["reattempts"]) == 1
    assert "booked for Tuesday, 22 Dec" in w.s.messages(w.cid)[-1]["text"]


def test_restart_after_an_unclear_write_reuses_the_key(make_world):
    """The TMS booked it, we never heard back, and the process died. Nothing is booked again."""
    from app.agent import Agent
    from app.service import Service
    w = make_world()
    w.chat("tomorrow evening")
    w.tms.p_lost = 1.0
    w.say("yes")
    assert w.conv["status"] == "saving" and len(w.ship["reattempts"]) == 1
    w.tms.p_lost = 0.0
    fresh = Agent(Service(w.s.db, w.tms.client_factory))
    fresh.finish_saving(w.cid)
    assert w.conv["status"] == "resolved" and len(w.ship["reattempts"]) == 1


def test_one_reminder_then_the_desk(world):
    from app.worker import Worker
    world.chat()
    worker = Worker(world.agent)
    for minutes in range(0, 300, 5):
        clock.freeze(datetime(2026, 12, 21, 10 + minutes // 60, minutes % 60, tzinfo=clock.IST))
        worker.chase_silence()
    assert len(world.s.messages(world.cid)) == 2
    assert world.conv["status"] == "handoff" and world.conv["outcome"] == "no_reply"


def test_no_reminder_at_night(world):
    from app.worker import Worker
    world.chat()
    clock.freeze(datetime(2026, 12, 21, 23, 0, tzinfo=clock.IST))
    Worker(world.agent).chase_silence()
    assert len(world.s.messages(world.cid)) == 1


def test_human_takeover_silences_the_agent_but_not_stop(world):
    world.chat()
    world.s.set_conv(world.conv, mode="human")
    assert world.say("tomorrow evening") == []
    assert world.say("STOP") == [T["opted_out"]["en"]]
    assert world.ship["opt_outs"] == 1


def test_brand_that_does_not_allow_prepaid(world, monkeypatch):
    monkeypatch.setattr("app.agent.brand_config", lambda b: {"tone": "warm", "languages": ["en"], "actions": ["reattempt"]})
    world.chat("can I pay online?", reason="COD_NOT_READY")
    assert world.ship["payment_mode"] == "COD" and world.conv["status"] == "handoff"


def test_timeline_tells_the_whole_story(world):
    world.chat("14, MG Road, near City Mall, 400021", "yes", reason="ADDRESS_ISSUE")
    kinds = [e["kind"] for e in world.s.db.all("SELECT kind FROM events ORDER BY id")]
    assert kinds == ["ndr_received", "conversation_started", "message_agent", "message_customer", "pincode_checked", "message_agent",
                     "message_customer", "customer_confirmed", "write_requested", "write_done", "message_agent"]
