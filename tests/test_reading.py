"""Reading a message: unusual wording, words that look alarming but are not, buttons and the menu."""
from datetime import date
from pathlib import Path

import pytest

from app.nlu import parse
from evals.phrase_check import main as phrase_check  # noqa: F401  (kept importable)
from evals.phrase_check import FLAGS, INFO, load, read

TODAY = date(2026, 12, 21)
TRICKY = [line.split(" | ", 1) for line in (Path(__file__).parents[1] / "evals/not_what_it_looks_like.txt").read_text(encoding="utf-8").splitlines()
          if " | " in line and not line.startswith("#")]


@pytest.mark.parametrize("flags,text", TRICKY)
def test_not_what_it_looks_like(flags, text):
    p = parse(text.strip(), TODAY)
    assert not [f for f in flags.split(",") if getattr(p, f)]


def test_unusual_phrases_are_rarely_misread():
    got = [(FLAGS.get(label) or INFO[label], read(text)) for label, text in load()]
    assert sum(a == b for a, b in got) / len(got) > 0.94
    assert sum(b is not None and a != b for a, b in got) / len(got) < 0.03


@pytest.mark.parametrize("lang", ["en", "hinglish", "hi", "ta"])
def test_every_button_does_what_it_says(make_world, lang):
    def world(*turns, **kw):
        w = make_world()
        w.chat(*turns, lang="hi" if lang == "hinglish" else lang, **kw)
        w.s.set_conv(w.conv, lang=lang)
        return w
    gibberish = "zzkx qwrt"
    want = [("ask", "when"), ("ask", "address"), ("prepaid", True), ("rto", True), ("status", "handoff")]
    for number, (kind, value) in enumerate(want, 1):
        for by_number in (True, False):
            w = world(gibberish)
            buttons = w.agent.quick_replies(w.conv)
            assert len(buttons) == 5
            w.say(str(number) if by_number else buttons[number - 1])
            c = w.conv
            assert {"ask": c["state"].get("ask"), "status": c["status"], **c["state"].get("draft", {})}[kind] == value, (number, by_number, w.log)
    for i in range(3):  # a day button, then the yes button, books that day
        w = world()
        w.say(w.agent.quick_replies(w.conv)[i])
        assert w.conv["state"]["ask"] == "confirm", w.log
        w.say(w.agent.quick_replies(w.conv)[0])
        assert len(w.ship["reattempts"]) == 1
        assert w.agent.quick_replies(w.conv) == []
    w = world({"en": "tomorrow", "hinglish": "kal aana", "hi": "कल", "ta": "நாளை"}[lang])
    assert len(w.agent.quick_replies(w.conv)) == 3
    w.say(w.agent.quick_replies(w.conv)[2])
    w.say(w.agent.quick_replies(w.conv)[1])  # "No, change it"
    assert not w.ship["reattempts"] and w.conv["state"]["ask"] == "when"


def test_a_number_means_a_choice_only_right_after_the_menu(world):
    world.chat("4")
    assert not world.conv["state"].get("draft", {}).get("rto")


def test_three_unclear_messages_reach_a_person(world):
    world.chat("zzkx", "qwpl mnb", "vvbn")
    assert world.conv["status"] == "handoff"


NOT_RECEIVED = """मैं शाम को घर पहुँचता हूँ
सूरज ढलने के बाद ही घर पहुँचता हूँ
पार्सल कब पहुँचेगा
कल शाम तक पहुँचा दो
main shaam ko ghar pahunchta hu
ghar pahunchunga raat ko
parcel kab pahunchega
kal subah pahuncha do
main ghar pahunch gaya hu, ab bhej do
मैं घर पहुँच गया हूँ, अब भेज दो
i reached home late yesterday, come tomorrow evening
i came back from office at 8, come tomorrow evening
நாளைக்கு வீட்டுக்கு வந்துடுவேன்
naan evening veettuku vandhuduven""".splitlines()
WAS_RECEIVED = """पार्सल पहुँच गया
पार्सल पहुँच चुका है
kal hi pahunch gaya tha
the package has reached me
பார்சல் வந்துடுச்சு
parcel vandhachu""".splitlines()


@pytest.mark.parametrize("text", NOT_RECEIVED)
def test_reaching_home_is_not_receiving_the_parcel(text):
    assert not parse(text, TODAY).received


@pytest.mark.parametrize("text", WAS_RECEIVED)
def test_a_parcel_that_arrived_is_received(text):
    assert parse(text, TODAY).received


def test_deliver_tomorrow_morning_in_hinglish_books_it(world):
    world.chat("kal subah pahuncha do", "haan")
    assert [(r["date"], r["slot"]) for r in world.ship["reattempts"]] == [("2026-12-22", "morning")]


@pytest.mark.parametrize("text", ["ஆர்டர் கேன்சல் பண்ணாதீங்க", "ஆர்டரை ரத்து செய்யாதீங்க", "கேன்சல் பண்ண வேண்டாம்"])
def test_do_not_cancel_in_tamil_keeps_the_order(text):
    p = parse(text, TODAY)
    assert p.keep and not p.cancel


def test_being_at_the_office_is_not_a_wrong_address():
    assert not parse("main kal office mein rahunga, parso ghar pe", TODAY).address_bad
