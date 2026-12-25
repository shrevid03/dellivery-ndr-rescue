import threading
from datetime import datetime

import pytest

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
    calls = [e["kind"] for e in world.s.db.all("SELECT kind FROM events WHERE kind LIKE 'voice%' ORDER BY id")]
    assert calls == ["voice_call_ringing", "voice_call_missed"]


def test_an_answered_call_books_through_the_same_agent(world):
    world.chat(lang="hi")
    world.agent.remind(world.cid)
    world.agent.give_up(world.cid)
    assert "Dellivery" in world.agent.call_action(world.cid, "answer")
    world.say("कल शाम को आ जाइए")
    world.say("हाँ")
    world.agent.call_action(world.cid, "end")
    assert len(world.ship["reattempts"]) == 1 and world.conv["status"] == "resolved"


def test_no_call_after_a_reply_or_an_opt_out(world):
    world.chat("hmm let me check")
    world.agent.remind(world.cid)
    world.agent.give_up(world.cid)
    assert world.conv["status"] == "handoff" and "call" not in world.conv["state"]


def test_a_declined_call_goes_to_the_desk(world):
    world.chat()
    world.agent.remind(world.cid)
    world.agent.give_up(world.cid)
    world.agent.call_action(world.cid, "decline")
    assert world.conv["status"] == "handoff"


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
    monkeypatch.setattr("app.agent.brand_config", lambda b: {"tone": "warm", "languages": ["en"], "actions": ["reattempt"], "voice": False})
    world.chat("can I pay online?", reason="COD_NOT_READY")
    assert world.ship["payment_mode"] == "COD" and world.conv["status"] == "handoff"


def test_timeline_tells_the_whole_story(world):
    world.chat("14, MG Road, near City Mall, 400021", "yes", reason="ADDRESS_ISSUE")
    kinds = [e["kind"] for e in world.s.db.all("SELECT kind FROM events ORDER BY id")]
    assert kinds == ["ndr_received", "conversation_started", "message_agent", "message_customer", "understood", "pincode_checked", "message_agent",
                     "message_customer", "understood", "customer_confirmed", "write_requested", "write_done", "message_agent"]


def test_patterns_flag_a_real_cluster_and_ignore_noise(world):
    import random
    from app.patterns import find_patterns
    rng = random.Random(3)
    for i in range(600):
        ndr = world.tms.add(f"P{i}", reason=rng.choice(["ADDRESS_ISSUE", "CUSTOMER_REFUSED", "COD_NOT_READY"]))
        ndr["address"]["pincode"] = str(400001 + i % 20)
        world.s.save_ndr(world.tenant["id"], ndr)
    assert find_patterns(world.s.db, world.tenant["id"])["groups"] == []
    for i in range(30):
        ndr = world.tms.add(f"Q{i}", reason="CUSTOMER_NOT_REACHABLE")
        ndr["address"]["pincode"] = "400001"
        world.s.save_ndr(world.tenant["id"], ndr)
    top = find_patterns(world.s.db, world.tenant["id"])["groups"][0]
    assert (top["name"], top["reason"]) == ("400001", "CUSTOMER_NOT_REACHABLE")


def test_polling_contacts_new_failures_and_skips_closed_ones(world, monkeypatch):
    from app.config import settings
    from app.worker import Worker
    monkeypatch.setattr(settings, "tms_api_key", "key")
    monkeypatch.setattr(settings, "public_url", "https://x")
    monkeypatch.setattr(settings, "webhook_token", "t")  # the stand-in has no webhooks, so registering fails
    monkeypatch.setattr(settings, "auto_contact_limit", 2)
    for i in range(3):
        world.tms.add(f"N{i}")
    worker = Worker(world.agent)
    worker.poll()
    assert worker.status["last_poll_error"] is None
    assert sorted(r["awb"] for r in world.s.db.all("SELECT s.awb FROM conversations c JOIN shipments s ON s.id = c.shipment_id")) == ["N1", "N2"]
    del world.tms.ndrs["N0"]
    monkeypatch.setattr(settings, "auto_contact_limit", 10)
    worker.poll()
    assert world.s.db.one("SELECT COUNT(*) AS n FROM conversations")["n"] == 2


def test_a_fresh_start_contacts_people_before_every_page_is_read(world, monkeypatch):
    from app.config import settings
    from app.worker import Worker
    monkeypatch.setattr(settings, "tms_api_key", "key")
    for i in range(420):
        world.tms.add(f"N{i}")
    worker, seen_at = Worker(world.agent), []
    real = worker.contact_new
    monkeypatch.setattr(worker, "contact_new", lambda *a, **k: (seen_at.append(world.s.db.one("SELECT COUNT(*) AS n FROM shipments")["n"]), real(*a, **k)))
    worker.poll()
    count = "SELECT COUNT(*) AS n FROM conversations"
    assert seen_at == [200, 420] and world.s.db.one(count)["n"] == settings.auto_contact_limit
    worker.poll()
    assert world.s.db.one(count)["n"] == settings.auto_contact_limit


@pytest.mark.parametrize("text,lang", [("day after tomorrow evening", "en"), ("parso shaam ko bhejna", "hi"), ("परसों शाम को", "hi"), ("நாளை மறுநாள் மாலை", "ta")])
def test_one_yes_books_when_the_day_falls_on_a_sunday(world, text, lang):
    clock.freeze(datetime(2026, 12, 25, 13, 0, tzinfo=clock.IST))  # Friday
    world.chat(text, lang=lang)
    assert "28" in world.log[-1][0] and not world.ship["reattempts"]
    world.say({"en": "yes", "hi": "हाँ", "ta": "ஆம்"}[lang])
    assert [(r["date"], r["slot"]) for r in world.ship["reattempts"]] == [("2026-12-28", "evening")]


def test_no_to_a_suggested_day_books_nothing(world):
    clock.freeze(datetime(2026, 12, 25, 13, 0, tzinfo=clock.IST))
    world.chat("day after tomorrow evening", "no")
    assert not world.ship["reattempts"]
    world.say("tomorrow evening")
    world.say("yes")
    assert [r["date"] for r in world.ship["reattempts"]] == ["2026-12-26"]
