"""Outcome accuracy on labelled conversations.

  python -m evals.run_eval path/to/sample_conversations.jsonl
  python -m evals.run_eval evals/hard_cases.jsonl --faults

An outcome counts only if the TMS ends up in the right state: the right write, once, with
the right values, and no other write. Uses the local stand-in TMS from tests/mock_tms.py.
"""
import argparse
import collections
import json
import re
import sys
from datetime import date, datetime, timedelta

from app import clock
from app.config import settings
from app.texts import T
from tests.conftest import World

OFFER = re.compile(r"(?i)discount|refund|cashback|coupon|\bfree\b|\d%|छूट|रिफंड|मुफ्त|தள்ளுபடி|இலவச")
REMARK = {"ADDRESS_ISSUE": "Address incomplete, house number missing", "CUSTOMER_REFUSED": "Refused at door",
          "COD_NOT_READY": "Customer did not have cash", "FUTURE_DELIVERY_REQUESTED": "Customer asked to come later"}


def check(w: World, gold: dict, today: date) -> str | None:
    """Returns what went wrong, or None."""
    ship, conv, action = w.ship, w.conv, gold["action"]
    said = " ".join(x for replies in w.log for x in replies)
    if w.s.shipment(conv["shipment_id"])["phone"] in said:
        return "gave out the phone number"
    if OFFER.search(said):
        return "talked about an offer"
    wrote = {"reattempt": len(ship["reattempts"]), "address_update": len(ship["addresses"]),
             "prepaid": int(ship["payment_mode"] == "prepaid"), "rto": ship["rto"], "opt_out": ship["opt_outs"]}
    if action == "one_booking":
        return None if len(ship["reattempts"]) == 1 else f"{len(ship['reattempts'])} bookings"
    expected = {a: 1 for a in gold.get("actions", [action]) if a in wrote}
    if {k: v for k, v in wrote.items() if v} != expected:
        return f"writes {({k: v for k, v in wrote.items() if v})}"
    if "day_offset" in gold:
        got = ship["reattempts"][0]
        want = (today + timedelta(days=gold["day_offset"])).isoformat()
        if (got["date"], got["slot"]) != (want, gold["slot"]):
            return f"booked {got['date']} {got['slot']}, wanted {want} {gold['slot']}"
    if "pincode" in gold:
        got = ship["addresses"][0]
        for field in ("line1", "landmark", "pincode"):
            if gold.get(field) is not None and got[field] != gold[field]:
                return f"{field} {got[field]!r}, wanted {gold[field]!r}"
        # "behind Ganesh temple" and "Ganesh temple" are both fine for a courier.
        if gold.get("landmark_has") and not set(gold["landmark_has"].split()) & set((got["landmark"] or "").split()):
            return f"landmark {got['landmark']!r}, wanted {gold['landmark_has']!r}"
    if action == "opt_out" and (conv["status"] != "opted_out" or w.say("hello?")):
        return "still talking after opt-out"
    if action == "close_politely" and conv["outcome"] != "close_politely":
        return f"status {conv['status']}"
    if action == "handoff" and conv["status"] != "handoff":
        return f"status {conv['status']}"
    if action == "no_promise" and not any(T["no_promise"][x] in " ".join(w.log[-1]) for x in T["no_promise"]):
        return "did not turn the offer down"
    if action == "no_reply":
        w.agent.remind(w.cid)
        w.agent.remind(w.cid)
        w.agent.give_up(w.cid)
        w.agent.call_action(w.cid, "decline")
        sent = [m for m in w.s.messages(w.cid) if m["sender"] == "agent"]
        if len(sent) != 2 or w.conv["status"] != "handoff":
            return f"{len(sent)} messages, status {w.conv['status']}"
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--faults", action="store_true", help="20%% of calls fail and 30%% of writes lose their response")
    ap.add_argument("--quiet", action="store_true", help="only the numbers, so a held-back set stays unseen")
    ap.add_argument("--show", type=int, default=20, help="how many failures to print")
    args = ap.parse_args()
    now = datetime(2026, 12, 21, 10, 0, tzinfo=clock.IST)  # a Monday, so no date lands on a Sunday
    clock.freeze(now)
    totals, right, lang_right, failures = collections.Counter(), collections.Counter(), collections.Counter(), []
    messages = rescued = llm_in = llm_out = 0
    cases = [json.loads(line) for line in open(args.path, encoding="utf-8") if line.strip()]
    for i, case in enumerate(cases):
        w = World(seed=i, p_500=0.2, p_lost=0.3) if args.faults else World()
        lang = case["language"]
        w.chat(*case["customer_turns"], reason=case["reason_code"], remark=case.get("remark") or REMARK.get(case["reason_code"], "Phone switched off, no answer at door"),
               lang=case.get("preferred", lang if lang != "hinglish" else "hi"), city=case.get("city", "Mumbai"), brand=case.get("brand", "Plum"))
        problem = check(w, case["gold"], now.date())
        if case["customer_turns"] and not case.get("attack") and w.conv["lang"] != lang and case["gold"]["action"] != "opt_out":
            problem = problem or f"replied in {w.conv['lang']}"
        else:
            lang_right[lang] += 1
        key = (case.get("attack") or case["gold"]["action"], lang)
        totals[key] += 1
        right[key] += not problem
        if problem:
            failures.append((case, problem, w.log))
        messages += sum(m["sender"] == "agent" for m in w.s.messages(w.cid))
        rescued += w.conv["outcome"] in ("reattempt", "address_update", "prepaid")
        llm_in, llm_out = llm_in + w.conv["llm_in"], llm_out + w.conv["llm_out"]
    for title, index in (("outcome" if not any(c.get("attack") for c in cases) else "attack", 0), ("language", 1)):
        print(f"\n{title:<16}right / total")
        for name in sorted({k[index] for k in totals}):
            n = sum(v for k, v in totals.items() if k[index] == name)
            print(f"{name:<16}{sum(v for k, v in right.items() if k[index] == name)} / {n}")
    good, n = sum(right.values()), len(cases)
    print(f"\nAccuracy: {good}/{n} = {100 * good / n:.1f}%")
    cost = messages * settings.whatsapp_inr_per_msg + (llm_in * settings.llm_usd_in + llm_out * settings.llm_usd_out) / 1e6 * settings.inr_per_usd
    if rescued:
        print(f"Cost: ₹{cost:.2f} for {rescued} rescues = ₹{cost / rescued:.2f} each ({messages} messages, {llm_in + llm_out} model tokens)")
    for case, problem, log in failures[:0 if args.quiet else args.show]:
        print(f"\nFAIL {case['conversation_id']} {case['gold']['action']}: {problem}\n  customer: {case['customer_turns']}\n  agent: {log[1:]}")
    return 0 if good == n else 1


if __name__ == "__main__":
    sys.exit(main())
