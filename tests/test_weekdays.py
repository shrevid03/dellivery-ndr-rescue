"""Weekday names the way people type them, areas named after a day, and questions that went in circles.
Found on 26 Dec 2026: "somvar subah bhej do" was not read as Monday."""
from datetime import date, datetime

import pytest

from app import clock
from app.nlu import parse

SATURDAY = date(2026, 12, 26)
NAMES = [
    "monday mon munday mondy somwar somwaar somvar somvaar sombar thingal thingakizhamai tingal सोमवार मंडे திங்கள் திங்கட்கிழமை மண்டே",
    "tuesday tue tuseday mangalwar mangalwaar mangalvar mangalvaar mangalbar mangal sevvai chevvai मंगलवार मंगल ट्यूसडे செவ்வாய் செவ்வாய்க்கிழமை",
    "wednesday wed wensday wednsday budhwar budhwaar budhvar budhvaar budwar budhbar budh budhan pudhan बुधवार बुध வெட்னஸ்டே புதன் புதன்கிழமை",
    "thursday thu thurs thrusday guruwar guruwaar guruvar guruvaar brihaspativar veervar veerwar viyazhan viyalan vyazhan गुरुवार गुरूवार बृहस्पतिवार வியாழன் வியாழக்கிழமை",
    "friday fri firday shukrawar shukravar shukravaar sukravar sukrawar shukarvar jumma शुक्रवार फ्राइडे வெள்ளி வெள்ளிக்கிழமை velli",
    "saturday sat saterday shaniwar shaniwaar shanivar shanivaar sanivar saniwar शनिवार சனி சனிக்கிழமை sani",
    "sunday sun raviwar raviwaar ravivar ravivaar rabibar itwar itvar itwaar etwar रविवार इतवार संडे ஞாயிறு சண்டே nyayiru gnayiru",
]


@pytest.mark.parametrize("weekday,name", [(i, n) for i, names in enumerate(NAMES) for n in names.split()])
def test_every_common_spelling_of_a_weekday(weekday, name):
    for form in ("{}", "{} subah bhej do", "{} ko aana", "{} evening please"):
        when = parse(form.format(name), SATURDAY).when
        assert when.day and when.day.weekday() == weekday, form.format(name)


@pytest.mark.parametrize("text", [
    "Budhwar Peth me rehta hoon", "Flat 3, Somwar Peth, Pune 411011", "Shaniwar Wada ke paas", "Raviwar Peth", "12 Mangalwar Peth, near post office, 411011",
    "sunday market ke paas", "Mangal Bazar road", "सोमवार पेठ", "Budh Vihar, Delhi", "my name is Mangal", "Mangal Pandey here", "Jumma Masjid ke paas", "sevai nalla illa",
    "velai mudinchu", "Mr Mondal here", "Sundar", "Budhia chowk", "somvar ko nahi", "mangalvar ko mat bhejna"])
def test_these_name_no_delivery_day(text):
    assert parse(text, SATURDAY).when.day is None


def test_a_day_named_area_does_not_hide_the_real_day():
    assert parse("Somwar Peth, deliver on tuesday", SATURDAY).when.day == date(2026, 12, 29)
    assert parse("monday, road is closed on tuesday side", SATURDAY).when.day.weekday() in (0, 1)


@pytest.fixture
def saturday(world):
    clock.freeze(datetime(2026, 12, 26, 15, 0, tzinfo=clock.IST))
    return world


@pytest.mark.parametrize("text", ["somvar subah bhej do", "Somvaar subah", "monday morning", "सोमवार सुबह भेज दो", "திங்கட்கிழமை காலை"])
def test_monday_morning_books_monday_morning(saturday, text):
    saturday.chat(text)
    assert "28" in saturday.log[-1][0]
    saturday.say("haan")
    [r] = saturday.ship["reattempts"]
    assert (r["date"], r["slot"]) == ("2026-12-28", "morning")


@pytest.mark.parametrize("reason", ["CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED", "COD_NOT_READY"])
@pytest.mark.parametrize("first", ["haan", "bhej do", "subah bhej do", "somvar ko bhej do", "kal shaam", "yes", "हाँ", "ஆம்"])
def test_yes_again_and_again_never_gets_the_same_question_twice(saturday, reason, first):
    saturday.chat(first, reason=reason)
    for _ in range(4):
        before = saturday.log[-1]
        if saturday.ship["reattempts"]:
            break
        assert saturday.say("haan") != before
    [r] = saturday.ship["reattempts"]
    shown = [reply for reply in saturday.log[-2]][0]
    assert str(int(r["date"][-2:])) in shown, "booked only what was read back"


def test_no_to_the_offered_day_books_nothing(saturday):
    saturday.chat("subah bhej do", "haan")
    assert saturday.conv["state"]["ask"] == "confirm"
    saturday.say("nahi")
    assert not saturday.ship["reattempts"] and saturday.conv["state"]["ask"] == "when"


def test_an_offer_for_today_is_never_a_slot_that_is_over(saturday):
    saturday.chat("aaj bhej do", "haan")
    draft = saturday.conv["state"]["draft"]
    assert (draft["date"], draft["slot"]) == ("2026-12-26", "afternoon") or draft["slot"] == "evening"


def test_yes_is_not_a_landmark(saturday):
    saturday.chat("my address is Flat 3, Somwar Peth, Pune 411011", reason="ADDRESS_ISSUE")
    assert saturday.conv["state"]["ask"] == "landmark"
    saturday.say("yes")
    assert saturday.conv["state"]["ask"] == "landmark"
    saturday.say("yes, near SBI ATM")
    assert "SBI ATM" in saturday.conv["state"]["draft"]["address"]["landmark"]
    assert "Somwar Peth" in saturday.log[-1][0] and "28" not in saturday.log[-1][0]


def test_two_bare_yeses_move_on_without_a_landmark(saturday):
    saturday.chat("my address is Flat 3, Somwar Peth, Pune 411011", "yes", "haan", reason="ADDRESS_ISSUE")
    assert saturday.conv["state"]["ask"] == "confirm" and not saturday.conv["state"]["draft"]["address"].get("landmark")
