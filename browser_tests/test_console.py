"""The main paths a judge takes through the console, in a real browser."""
import re

import pytest
from playwright.sync_api import expect

from browser_tests.conftest import PHONE

PAGES = ("tower", "inbox", "play", "impact", "trust", "map")


def slide(page, name, value):
    page.locator(f"#s_{name}").evaluate("(n, v) => { n.value = v; n.dispatchEvent(new Event('input', { bubbles: true })); }", str(value))


def test_the_guided_tour_reaches_the_end(visit):
    page = visit(met=False)
    page.locator("#invite [data-tour]").click()
    for step, name in enumerate(["tower"] * 4 + ["inbox"] * 3 + ["play", "trust", "impact", "map"], 1):
        expect(page.locator("#g-n")).to_have_text(f"{step} of 11")
        expect(page.locator("#g-t")).not_to_be_empty()
        expect(page.locator(f"#p-{name}")).to_be_visible()
        page.locator("#g-next").click()
    expect(page.locator(".guide")).to_have_count(0)
    page.reload()
    expect(page.locator("#invite")).to_be_hidden()


def test_a_town_pin_opens_that_customers_chat(visit, site):
    page = visit()
    spot = page.wait_for_function("""() => { const r = city.canvas.getBoundingClientRect(), pins = city.pins;
        for (const p of pins) { if (!p.sx) continue; const x = p.sx + r.left, y = p.sy + r.top;
          if (document.elementFromPoint(x, y) === city.canvas && !pins.some(q => q !== p && Math.hypot(q.sx - p.sx, q.sy - p.sy) < 40)) return { x, y, id: p.chat.id }; }
        return null; }""").json_value()
    assert spot["id"] in site.ids.values()
    page.mouse.click(spot["x"], spot["y"])
    page.wait_for_url(f"**/#inbox/{spot['id']}")
    expect(page.locator("#stream .bubble").first).to_be_visible()


def test_switching_the_source_changes_the_chats_and_the_label(visit):
    page = visit("#inbox")
    rows = page.locator("#list .row")
    expect(rows).to_have_count(5)
    page.select_option("#source", "demo")
    expect(rows).to_have_count(1)
    expect(rows.first).to_contain_text("Demo Customer")
    page.select_option("#source", "example")
    expect(rows.first).to_contain_text("Recorded")
    page.locator("nav a[data-page=tower]").click()
    expect(page.locator("#mixtext")).to_contain_text("recorded examples, not live chats")
    page.select_option("#source", "live")
    expect(page.locator("#mixtext")).not_to_contain_text("recorded examples")


def test_a_person_takes_over_replies_and_hands_back(visit, site):
    page = visit("#inbox/" + site.ids["person"])
    expect(page.locator("#reply")).to_be_hidden()
    page.locator("#act-takeover").click()
    page.locator("#text").fill("Hello, this is the desk. How can I help?")
    page.locator("#reply button").click()
    expect(page.locator("#stream .bubble.ops")).to_contain_text("this is the desk")
    assert site.s.conv(site.ids["person"])["mode"] == "human"
    page.locator("#act-handback").click()
    expect(page.locator("#act-takeover")).to_be_visible()
    expect(page.locator("#reply")).to_be_hidden()
    assert site.s.conv(site.ids["person"])["mode"] == "agent"


def test_a_recorded_scenario_plays_to_the_end(visit):
    page = visit("#play/outage")
    expect(page.locator("#sc-title")).to_have_text("The TMS goes down")
    step = page.locator("#pl-step")
    for _ in range(40):
        if step.is_disabled():
            break
        step.click()
    expect(step).to_be_disabled()
    said = page.locator("#ph-stream .bubble.agent").all_text_contents()
    expect(page.locator("#pl-log")).to_contain_text("will retry")
    assert len(said) >= 4
    page.locator("#pl-reset").click()
    page.locator("#pl-play").click()
    expect(page.locator("#pl-play")).to_have_text("Pause")


@pytest.mark.parametrize("now, goal, total, words, wide", [
    (31, 24, "₹24,500", "gross savings from 140 fewer returns", "now"),
    (31, 45, "−₹49,000", "a loss, from 280 more returns than today", "goal"),
    (31, 31, "₹0", "no change", "now"),
    (0, 0, "₹0", "no change", None),
    (0, 10, "−₹35,000", "a loss, from 200 more returns than today", "goal"),
])
def test_the_simulator_is_right_on_both_sides_of_today(visit, now, goal, total, words, wide):
    page = visit("#impact")
    slide(page, "now", 50), slide(page, "goal", 10)  # leave old values behind first
    for name, value in (("n", 2000), ("cost", 175), ("now", now), ("goal", goal)):
        slide(page, name, value)
    expect(page.locator("#simout strong")).to_have_text(total)
    expect(page.locator("#simout b")).to_contain_text(words)
    top = max(now, goal)
    for key, rate in (("now", now), ("goal", goal)):
        expect(page.locator(f"#ct-{key}")).to_contain_text(f"{20 * rate:,} returns")
        width = float(page.locator(f"#cb-{key}").evaluate("n => parseFloat(n.style.width)"))
        assert width == pytest.approx(100 * rate / top if top else 0, abs=0.1)
        assert wide != key or width == 100
    assert page.locator("#hundred .back").count() == min(now, goal)
    assert page.locator("#hundred .more").count() == max(0, goal - now) and page.locator("#hundred .saved").count() == max(0, now - goal)


def test_reads_and_writes_show_their_own_health(visit, site):
    page = visit("#trust")
    card = lambda name: page.locator("#health .card", has_text=name)  # noqa: E731
    expect(page.locator("#health .card")).to_have_count(5)
    expect(card("TMS writes")).to_contain_text("Working")
    site.s.health.note("GET", "/v1/ndr")
    site.s.health.note("POST", "/v1/shipments/A/reattempt", "gave up after 10 attempts, last: 500")
    page.reload()
    expect(card("TMS reads")).to_contain_text("Working")
    expect(card("TMS writes")).to_contain_text("Failing")
    expect(page.locator("#br-text")).to_contain_text("Writes are failing, though reads are not")


def test_a_restart_does_not_claim_that_writes_work(visit, site):
    site.s.health.__init__()
    site.s.health.note("GET", "/v1/ndr")
    site.s.health.note("POST", "/v1/webhooks")
    page = visit("#trust")
    writes = page.locator("#health .card", has_text="TMS writes")
    expect(writes).to_contain_text("Not tried yet")
    site.s.health.note("POST", "/v1/sandbox/tenants", "gave up after 9 attempts, last: 500")
    page.reload()
    expect(writes).to_contain_text("Set-up failing")
    expect(page.locator("#br-text")).to_contain_text("Writes are failing")


def test_every_pair_of_rates_agrees_with_itself(visit):
    """The two rows, the result and the bars must tell one story at every slider position, half percents included."""
    page = visit("#impact")
    wrong = page.evaluate("""() => { const $ = i => document.getElementById(i), num = t => Number(t.replace(/[^0-9]/g, '')), bad = []; $('s_n').value = 500; $('s_cost').value = 105;
      for (let a = 0; a <= 120; a++) for (let b = 0; b <= 120; b++) { $('s_now').value = a / 2; $('s_goal').value = b / 2; $('s_goal').oninput();
        const [x, y] = ['now', 'goal'].map(k => num($('ct-' + k).textContent.split(' returns')[0])), total = $('simout').querySelector('strong').textContent, top = Math.max(a, b);
        const fine = num(total) === Math.abs(x - y) * 105 && total.startsWith('−') === b > a && Math.abs(parseFloat($('cb-now').style.width) - (top ? 100 * a / top : 0)) < .01 && Math.abs(parseFloat($('cb-goal').style.width) - (top ? 100 * b / top : 0)) < .01;
        if (!fine) bad.push([a / 2, b / 2]); } return bad; }""")
    assert wrong == []


def test_the_inspector_shows_one_write_and_checks_it(visit, site):
    page = visit("#inbox/" + site.ids["booked"])
    tx = page.locator("#side .tx")
    expect(tx).to_have_count(1)
    for words in ("Confirmed by the TMS", "What the customer agreed to", "ndr-", "Stored here first"):
        expect(tx).to_contain_text(words)
    page.get_by_role("button", name="Read the shipment back from the TMS").click()
    expect(tx).to_contain_text("Match: the TMS record holds exactly this change.")
    assert "Civil Lines" not in page.locator(".proof").inner_text()


def test_a_visitor_breaks_their_own_tms_and_nobody_else_notices(visit, site):
    page = visit("#play/try")
    before = site.s.db.one("SELECT COUNT(*) AS n FROM messages")["n"], len(site.tms.calls)
    page.select_option("#pr-fault", "writes_down")
    page.locator("#pr-start").click()

    def say(text):
        n = page.locator("#pr-stream .bubble.agent").count()
        page.locator("#pr-text").fill(text)
        page.locator("#pr-send").click()
        expect(page.locator("#pr-stream .bubble.agent")).to_have_count(n + 1)

    expect(page.locator("#pr-stream .bubble")).to_have_count(1)
    expect(page.locator("#pr-send")).to_be_enabled()
    say("day after tomorrow evening")
    say("yes")
    if page.locator("#pr-tx .tx").count() == 0:  # the day fell on a Sunday, so the agent offered the next one
        say("yes")
    last = page.locator("#pr-stream .bubble.agent").last
    expect(last).to_contain_text("still being saved")
    expect(page.locator("#pr-tx")).to_contain_text("Your stand-in TMS does not hold this change")
    page.select_option("#pr-fault", "none")
    expect(page.locator("#pr-why")).to_have_text("Every booking is saved.")
    expect(page.locator("#pr-retry")).to_be_enabled()
    page.locator("#pr-retry").click()
    expect(last).to_contain_text("booked")
    expect(page.locator("#pr-tx")).to_contain_text("Match: your stand-in TMS holds exactly this change.")
    assert (site.s.db.one("SELECT COUNT(*) AS n FROM messages")["n"], len(site.tms.calls)) == before


@pytest.mark.parametrize("name", PAGES)
def test_every_page_fits_a_phone(visit, name):
    page = visit("#" + name, size=PHONE, is_mobile=True, has_touch=True)
    expect(page.locator(f"#p-{name}")).to_be_visible()
    page.wait_for_load_state("networkidle")
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE["width"]
    expect(page.locator("nav a")).to_have_count(6)
    assert page.locator("nav a").last.bounding_box()["y"] < PHONE["height"]


@pytest.mark.parametrize("wide", (True, False))
def test_the_welcome_box_never_covers_the_private_chat(visit, wide):
    page = visit("#play/try", met=False, **({} if wide else {"size": PHONE, "is_mobile": True, "has_touch": True}))
    expect(page.locator("#pr-start")).to_be_visible()
    expect(page.locator("#invite")).to_be_hidden()


def test_the_first_page_leads_to_the_private_chat(visit):
    page = visit(met=False)
    expect(page.locator("#invite")).to_be_visible()
    page.locator("#herotry").click()
    page.wait_for_url("**/#play/try")
    expect(page.locator("#pr-start")).to_be_visible()
    expect(page.locator("#invite")).to_be_hidden()


def test_be_the_customer_works_on_a_phone(visit):
    page = visit("#play/try", size=PHONE, is_mobile=True, has_touch=True)
    page.select_option("#pr-lang", "ta")
    page.locator("#pr-start").tap()
    expect(page.locator("#pr-stream .bubble")).to_have_count(1)
    assert re.search(r"[\u0b80-\u0bff]", page.locator("#pr-stream .bubble").inner_text())
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE["width"]


@pytest.mark.parametrize("where,button", (("#play/try", "#ringbtn"), ("#map", "#road button:text('Let the agent ring me')")))
def test_one_click_rings_the_visitor(visit, site, where, button):
    page = visit(where)
    with page.context.expect_page() as opened:
        page.locator(button).click()
    phone = opened.value
    expect(phone.locator("#answer")).to_be_visible()
    rung = [i for i in (site.ids["open"], site.ids["quiet"]) if (site.s.conv(i)["state"].get("call") or {}).get("status") == "ringing"]
    assert len(rung) == 1 and phone.url.endswith(site.s.conv(rung[0])["token"])
    phone.locator("#decline").click()
    expect(phone.locator("#call")).to_be_hidden()
    assert site.s.conv(rung[0])["status"] == "handoff"


def test_with_nobody_quiet_to_ring_it_says_so(visit, site):
    for key in ("open", "quiet"):
        site.s.set_conv(site.s.conv(site.ids[key]), status="closed")
    page = visit("#play/try")
    page.locator("#ringbtn").click()
    expect(page.locator("#toast")).to_contain_text("No quiet live chat")
    expect(page.locator("#ringbtn")).to_be_enabled()
    assert len(page.context.pages) == 1


def test_the_desk_can_open_a_ringing_chat(visit, site):
    page = visit("#inbox/" + site.ids["quiet"])
    page.locator("#act-skip-wait", has_text="send reminder").click()
    page.locator("#act-skip-wait", has_text="ring customer").click()
    with page.context.expect_page() as opened:
        page.locator("#act-answer").click()
    expect(opened.value.locator("#answer")).to_be_visible()


@pytest.mark.parametrize("wide", (True, False))
def test_every_button_on_the_judges_map_can_be_pressed(visit, wide):
    page = visit("#map", **({} if wide else {"size": PHONE, "is_mobile": True, "has_touch": True}))
    buttons = page.locator("#road button")
    expect(buttons).to_have_count(9)
    for i in range(9):
        buttons.nth(i).click(trial=True)
