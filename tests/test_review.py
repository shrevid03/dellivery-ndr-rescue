"""Problems found in an outside code review on 26 Dec 2026, kept here so they stay fixed."""
import pytest

from app import clock
from app.config import settings
from app.worker import Worker


def two_chats(w):
    for awb in ("A", "B"):
        w.tms.add(awb, phone="9811111111")
    w.chat(awb="A")
    first = w.cid
    w.chat(awb="B")
    return first, w.cid


def sent(w, cid):
    return [m["text"] for m in w.s.messages(cid) if m["sender"] != "customer"]


def test_stop_covers_every_open_chat_of_that_customer(world):
    a, b = two_chats(world)
    before = sent(world, b)
    assert len(world.agent.receive(a, "STOP")) == 1
    assert world.s.conv(b)["status"] == "opted_out"
    assert world.agent.receive(b, "tomorrow evening") == [] and world.agent.receive(b, "yes") == []
    assert not world.agent.remind(b)
    world.agent.give_up(b)
    assert not (world.s.conv(b)["state"].get("call"))
    assert sent(world, b) == before


def test_stop_does_not_reach_another_customer(world):
    a, _ = two_chats(world)
    world.chat(awb="C", phone="9822222222")
    world.agent.receive(a, "STOP")
    assert world.say("tomorrow evening")


def test_no_message_leaves_after_a_stop_whoever_sends_it(world):
    a, b = two_chats(world)
    world.agent.receive(a, "STOP")
    conv = world.s.conv(b)
    world.s.set_conv(conv, status="active", mode="human")  # even if a chat is reopened by mistake
    ship = world.s.shipment(conv["shipment_id"])
    assert not world.s.add_message(conv, ship, "ops", "hello") and not world.s.add_message(conv, ship, "agent", "hello")
    assert "hello" not in sent(world, b)


def test_a_call_already_ringing_cannot_be_answered_after_a_stop(world):
    a, b = two_chats(world)
    world.agent.remind(b)
    world.agent.give_up(b)
    assert world.s.conv(b)["state"]["call"]["status"] == "ringing"
    world.agent.receive(a, "STOP")
    assert world.agent.call_action(b, "answer") is None


def test_a_confirmed_booking_is_still_saved_after_a_stop_but_silently(world):
    a, b = two_chats(world)
    world.agent.receive(b, "tomorrow evening")
    world.tms.fail_next = 99
    world.agent.receive(b, "yes")
    world.agent.receive(a, "STOP")
    world.tms.fail_next, before = 0, sent(world, b)
    world.agent.finish_saving(b)
    assert len(world.tms.ships["B"]["reattempts"]) == 1 and sent(world, b) == before
    assert world.s.conv(b)["status"] == "opted_out"


@pytest.mark.parametrize("question", ["is my delivery confirmed?", "tomorrow evening", "yes", "ok thanks", "when will it come", "how much do I pay?", "blah"])
def test_a_pending_booking_is_never_called_booked(world, question):
    world.chat("tomorrow evening")
    world.tms.fail_next = 99
    world.say("yes")
    reply = " ".join(world.say(question))
    assert "still being saved" in reply and "booked" not in reply and "all set" not in reply
    world.tms.fail_next = 0
    world.agent.finish_saving(world.cid)
    assert "booked" in sent(world, world.cid)[-1]
    assert "already booked" in " ".join(world.say("tomorrow evening"))
    assert len(world.ship["reattempts"]) == 1


def test_a_change_while_saving_goes_to_the_desk_and_books_once(world):
    world.chat("tomorrow evening")
    world.tms.fail_next = 99
    world.say("yes")
    assert "booked" not in " ".join(world.say("make it wednesday morning"))
    assert world.conv["status"] == "handoff"
    world.tms.fail_next = 0
    world.agent.finish_saving(world.cid)
    assert len(world.ship["reattempts"]) == 1 and world.conv["status"] == "handoff"


@pytest.mark.parametrize("dies_at", ["address", "reattempt"])
def test_a_crash_in_the_middle_of_a_plan_is_finished_after_a_restart(world, monkeypatch, dies_at):
    world.chat("House 9, Kamaraj Nagar, near Post Office, 560038. Deliver tomorrow evening", reason="ADDRESS_ISSUE")
    real = world.s.write

    def dies(conv, ship, action, payload):
        if action == dies_at:
            raise KeyboardInterrupt
        return real(conv, ship, action, payload)
    monkeypatch.setattr(world.s, "write", dies)
    with pytest.raises(KeyboardInterrupt):
        world.say("yes")
    monkeypatch.setattr(world.s, "write", real)
    world.s.db.run("UPDATE conversations SET updated_at = ?", (clock.ts() - 600,))
    Worker(world.agent).tick()
    assert len(world.ship["addresses"]) == 1 and len(world.ship["reattempts"]) == 1
    assert world.conv["status"] == "resolved" and "booked" in sent(world, world.cid)[-1]


def test_a_pilot_has_no_total_cap_only_a_limit_on_open_chats(world, monkeypatch):
    monkeypatch.setattr(settings, "auto_contact_limit", 0)
    monkeypatch.setattr(settings, "max_open_chats", 3)
    for i in range(8):
        world.tms.add(f"N{i}", phone=f"97{i:08d}")
        world.s.save_ndr(world.tenant["id"], world.tms.ndrs[f"N{i}"])
    count = "SELECT COUNT(*) AS n FROM conversations"
    worker = Worker(world.agent)
    worker.contact_new(world.tenant["id"])
    worker.contact_new(world.tenant["id"])
    assert world.s.db.one(count)["n"] == 3
    world.s.db.run("UPDATE conversations SET status = 'resolved'")
    worker.contact_new(world.tenant["id"])
    assert world.s.db.one(count)["n"] == 6


def test_cancelling_while_saving_drops_the_parts_not_sent_yet(world):
    world.chat("House 9, Kamaraj Nagar, near Post Office, 560038. Deliver tomorrow evening", reason="ADDRESS_ISSUE")
    world.tms.fail_next = 99
    world.say("yes")
    world.say("cancel the order")
    world.tms.fail_next = 0
    world.agent.finish_saving(world.cid)
    assert len(world.ship["addresses"]) == 1 and not world.ship["reattempts"]
    assert world.conv["status"] == "handoff" and "rto" not in str(world.ship.get("status")).lower()
