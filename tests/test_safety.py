import io
import json
import logging
import re

import pytest

from app import llm, masking
from app.config import settings
from app.masking import MaskingFilter, mask
from app.texts import T


def test_masks_what_customers_type():
    out = mask("I am Kavya, call 98765 43210 or +91-9876543210, Flat 302, pin 400021, mail a.b@c.co.in", ["Kavya"])
    assert not re.search(r"\d{4}|Kavya|302|a\.b@", out)


def test_logs_are_masked_whoever_writes_them():
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.addFilter(MaskingFilter())
    logger = logging.getLogger("t")
    logger.addHandler(handler)
    logger.error("customer %s at %s with key api_key=abcdef123456", "9876543210", "House 14")
    assert not re.search(r"9876543210|14|abcdef", buf.getvalue())


def test_the_model_never_sees_personal_data(world, monkeypatch):
    seen = []
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_api_key", "x")
    monkeypatch.setattr(llm, "_openai_compatible", lambda prompt: (seen.append(prompt), (json.dumps(
        {"intent": "unclear", "days_from_today": -1, "slot": "none", "language": "en"}), 10, 5))[1])
    world.chat("mmm Kavya Sharma here 9800000000 at 108 Civil Lines blah", phone="9800000000")
    assert seen and not re.search(r"(?i)kavya|sharma|9800000000|civil lines|108", seen[0].split("<message>")[1])


def test_address_text_never_goes_to_the_model(world, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_api_key", "x")
    monkeypatch.setattr(llm, "_openai_compatible", lambda p: pytest.fail("called"))
    world.chat("behind the old mill somewhere", "blah blah blah", reason="ADDRESS_ISSUE")


def test_a_model_answer_still_needs_a_yes(world, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_api_key", "x")
    monkeypatch.setattr(llm, "_openai_compatible", lambda p: (json.dumps(
        {"intent": "cancel_order", "days_from_today": -1, "slot": "none", "language": "en"}), 10, 5))
    world.chat("mujko nako he bhau")
    assert world.ship["rto"] == 0


def test_a_broken_model_does_not_break_the_chat(world, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "llm_api_key", "x")
    monkeypatch.setattr(llm, "_openai_compatible", lambda p: 1 / 0)
    assert world.chat("mujko nako he bhau")


def test_no_reply_offers_money():
    """Reads every sentence the agent can say. Only the refusal may mention an offer."""
    offer = re.compile(r"(?i)discount|refund|cashback|free|coupon|छूट|रिफंड|मुफ्त|தள்ளுபடி|இலவச|பணம் திரும்ப")
    for key, langs in T.items():
        for sentence in langs.values():
            assert not offer.search(sentence), key


def test_nothing_after_stop_even_for_a_new_failure(world):
    world.chat("STOP", awb="A", phone="9811111111")
    assert world.say("hello?") == [] and world.say("tomorrow evening") == []
    assert world.chat(awb="B", phone="9811111111") == []
    assert world.s.messages(world.cid) == []


def test_stop_counts_even_if_the_tms_is_down(make_world):
    w = make_world()
    w.chat()
    w.tms.p_500 = 1.0
    assert w.say("STOP") == [T["opted_out"]["en"]]
    assert w.say("hi") == [] and w.agent.remind(w.cid) is False
    w.tms.p_500 = 0.0
    for row in w.s.pending_writes():
        w.s.send(row, w.s.shipment(row["shipment_id"]))
    assert w.ship["opt_outs"] == 1


def test_console_hides_phone_numbers():
    assert masking.mask_phone("9811111121") == "98xxxxxx21"
