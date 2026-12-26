"""Digital twin: the real agent, worker and TMS client in a simulated pilot day.

  python -m evals.twin               all scenarios
  python -m evals.twin outage        one scenario

Only three things are simulated: the clock, the TMS (tests/mock_tms.py) and the customers.
How customers behave is an assumption, listed in BEHAVIOUR. So this shows whether the system
holds up under load and faults. It does not predict the real rescue rate.
"""
import collections
import heapq
import json
import logging
import random
import re
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta

import httpx

from app import clock
from app.agent import Agent
from app.config import settings
from app.db import DB
from app.service import Service
from app.tms import RateLimiter, TMSClient
from app.worker import Worker
from tests.mock_tms import MockTMS

START = datetime(2026, 12, 21, 9, 0, tzinfo=clock.IST)
SHARE = {"CUSTOMER_NOT_REACHABLE": 757, "ADDRESS_ISSUE": 462, "FUTURE_DELIVERY_REQUESTED": 270, "CUSTOMER_REFUSED": 266, "COD_NOT_READY": 245}  # from the 2,000 events
REMARK = {"ADDRESS_ISSUE": "Address incomplete, house number missing", "CUSTOMER_REFUSED": "Refused at door"}
BEHAVIOUR = {"answers the first message": 0.60, "answers only after the reminder": 0.10, "answers only the call": 0.08, "says STOP": 0.02, "is abusive": 0.03}
SCRIPTS = {
    "CUSTOMER_NOT_REACHABLE": [["kal shaam ko bhej do", "haan"], ["Tomorrow morning please", "yes"], ["நாளை மாலை வாருங்கள்", "ஆம்"], ["परसों सुबह", "हाँ"]],
    "FUTURE_DELIVERY_REQUESTED": [["day after tomorrow evening", "yes"], ["parso dopahar", "haan"]],
    "ADDRESS_ISSUE": [["B-17, Green Park, near SBI ATM, 400021", "yes"], ["Flat 302, Shanti Apartments", "400021", "City Mall", "yes"], ["14 MG Road, near temple, 999999", "sorry 400021", "yes"]],
    "CUSTOMER_REFUSED": [["I never ordered this", "yes"], ["wapas bhej do", "haan"], ["deliver it tomorrow evening", "yes"]],
    "COD_NOT_READY": [["can I pay online?", "yes"], ["cash ready hai, kal subah aana", "haan"]],
}
SCENARIOS = {
    "normal": dict(ndrs=300, hours=8, p_500=0.05, p_lost=0.05),
    "lossy": dict(ndrs=300, hours=8, p_500=0.20, p_lost=0.40),
    "outage": dict(ndrs=300, hours=8, p_500=0.05, p_lost=0.05, down=(3, 5)),
    "burst": dict(ndrs=400, hours=1, p_500=0.05, p_lost=0.05),
}


def run(name: str, seed: int = 11) -> dict:
    logging.disable(logging.CRITICAL)
    cfg, rng, now = SCENARIOS[name], random.Random(seed), [0.0]
    tms = MockTMS(seed=seed, p_500=cfg["p_500"], p_lost=cfg["p_lost"])

    def at(seconds):
        now[0] = max(now[0], seconds)
        clock.freeze(START + timedelta(seconds=now[0]))

    def handle(req):
        at(now[0] + 0.3)
        down = cfg.get("down")
        if down and down[0] * 3600 <= now[0] < down[1] * 3600:
            tms.calls.append((req.method, req.url.path))
            return httpx.Response(503, json={"error": "down"})
        return tms.handle(req)

    limiter = RateLimiter(settings.tms_rate_per_min, monotonic=lambda: now[0])
    at(0)
    service = Service(DB("sqlite:///:memory:"), lambda key: TMSClient(
        key, base_url="http://tms", transport=httpx.MockTransport(handle), sleep=lambda s: at(now[0] + s), monotonic=lambda: now[0], limiter=limiter))
    agent = Agent(service)
    worker = Worker(agent)
    tenant = service.tenant("twin", "main")
    settings.max_open_chats = 10 ** 6
    settings.auto_contact_limit, settings.tms_api_key = 10 ** 6, "twin"

    queue, tick = [], 0

    def later(seconds, job, *args):
        nonlocal tick
        tick += 1
        heapq.heappush(queue, (seconds, tick, job, args))

    failed_at, lags, waits = {}, [], []
    kinds = list(BEHAVIOUR) + ["never answers"]
    weights = list(BEHAVIOUR.values()) + [1 - sum(BEHAVIOUR.values())]

    def fail(i):
        awb = f"T{i}"
        who = random.Random(f"{seed}:{awb}")  # the same customers in every scenario, so only the system differs
        reason = who.choices(list(SHARE), list(SHARE.values()))[0]
        ndr = tms.add(awb, reason=reason, remark=REMARK.get(reason, ""), lang=who.choice(["en", "hi", "ta", None]))
        ndr["attempted_at"], failed_at[awb] = clock.now().isoformat(), now[0]
        later(now[0] + rng.uniform(1, 5), webhook, awb) if rng.random() < 0.7 else None  # "it drops events sometimes"

    def begin(ndr):
        ship = service.save_ndr(tenant["id"], ndr)
        if service.conv_for_shipment(ship["id"]):
            return
        conv, _ = agent.start(ship, "live")
        lags.append(now[0] - failed_at[ship["awb"]])
        who = random.Random(f"{seed}:{ship['awb']}:chat")
        kind = who.choices(kinds, weights)[0]
        turns = {"says STOP": ["STOP"], "is abusive": ["you useless idiots"]}.get(kind) or who.choice(SCRIPTS[ship["reason"]])
        if kind != "never answers":
            when = {"answers only after the reminder": "reminded", "answers only the call": "ringing"}.get(kind, "now")
            later(now[0] + who.expovariate(1 / 900), reply, conv["id"], turns, when)

    def webhook(awb):
        ndr = service.client(tenant["id"]).find_ndr(awb, background=True)
        if ndr:
            begin(ndr)

    def reply(cid, turns, when):
        conv = service.conv(cid)
        if when == "reminded" and not conv["reminded_at"] or when == "ringing" and (conv["state"].get("call") or {}).get("status") != "ringing":
            if conv["status"] == "active":
                later(now[0] + 40, reply, cid, turns, when)
            return
        if when == "ringing":
            agent.call_action(cid, "answer")
        before = now[0]
        agent.receive(cid, turns[0])
        waits.append(now[0] - before)
        if turns[1:]:
            later(now[0] + rng.expovariate(1 / 60), reply, cid, turns[1:], "now")

    def poll():
        try:
            for ndr in service.client(tenant["id"]).iter_ndrs():
                begin(ndr)
        except Exception:
            pass
        later(now[0] + settings.poll_interval_s, poll)

    def background():
        worker.tick()
        later(now[0] + 30, background)

    for i in range(cfg["ndrs"]):
        later(rng.uniform(0, cfg["hours"] * 3600), fail, i)
    later(60, poll)
    later(30, background)
    end = 11.5 * 3600  # half past eight, just before quiet hours
    while queue and queue[0][0] < end:
        when, _, job, args = heapq.heappop(queue)
        at(when)
        try:
            job(*args)
        except Exception as exc:
            if job is not webhook:
                raise
            del exc
    convs = service.db.all("SELECT * FROM conversations")
    rescued = [c for c in convs if c["outcome"] in ("reattempt", "address_update", "prepaid")]
    sent = service.db.one("SELECT COUNT(*) AS n FROM messages WHERE sender = 'agent'")["n"]
    # One message is right: "you will not hear from us again". Anything more is a failure.
    after_stop = sum(max(0, r["n"] - 1) for r in service.db.all(
        "SELECT COUNT(*) AS n FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.status = 'opted_out' AND m.sender = 'agent' AND m.created_at >= c.resolved_at GROUP BY c.id"))
    clock.freeze(None)
    return {
        "scenario": name, "ndrs": cfg["ndrs"], "contacted": len(convs), "contacted_30min_pct": round(100 * sum(x <= 1800 for x in lags) / cfg["ndrs"], 1),
        "median_contact_min": round(statistics.median(lags) / 60, 1), "rescued_pct": round(100 * len(rescued) / max(1, len(convs)), 1),
        "median_resolve_min": round(statistics.median((c["resolved_at"] - c["started_at"]) / 60 for c in rescued), 1), "slowest_reply_s": round(max(waits)),
        "double_booked": sum(len(s["reattempts"]) > 1 for s in tms.ships.values()), "extra_after_stop": after_stop,
        "unsaved_writes": service.db.one("SELECT COUNT(*) AS n FROM writes WHERE status = 'pending'")["n"],
        "desk_reasons": dict(collections.Counter(re.sub(r"[\d-]{6,}", "…", c["handoff_reason"]) for c in convs if c["status"] == "handoff")),
        "desk": sum(c["status"] == "handoff" for c in convs), "tms_calls": len(tms.calls), "cost_per_rescue": round(sent * settings.whatsapp_inr_per_msg / len(rescued), 2)}


def main() -> int:
    names = sys.argv[1:] or list(SCENARIOS)
    began = time.time()
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run, names))
    rows = [k for k in results[0] if k not in ("scenario", "desk_reasons")]
    print(f"{'':<22}" + "".join(f"{r['scenario']:>12}" for r in results))
    for k in rows:
        print(f"{k:<22}" + "".join(f"{r[k]:>12}" for r in results))
    for r in results:
        print(f"desk, {r['scenario']}: {r['desk_reasons']}")
    print(f"\n{time.time() - began:.0f}s. Customer behaviour is assumed: {json.dumps(BEHAVIOUR)}")
    return int(any(r["double_booked"] or r["extra_after_stop"] for r in results))


if __name__ == "__main__":
    sys.exit(main())
