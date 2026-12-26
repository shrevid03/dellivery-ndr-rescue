"""Checks the agent against the real TMS sandbox, the way the graders do.

  python scripts/live_check.py                       runs the app in this process
  python scripts/live_check.py https://my-app.host   uses a deployed app

Makes its own sandbox tenant (or uses the one in LIVE_CHECK_KEY, for when the sandbox cannot make one), plays customers through the test hooks, then reads each
shipment back from the TMS. Prints the shape of every TMS response, with values left out.
"""
import json
import os
import re
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(EVAL_HOOKS_ENABLED="true", POLL_ENABLED="false", DATABASE_URL=f"sqlite:///{tempfile.mkdtemp()}/live.db")
from app import clock  # noqa: E402
from app.agent import next_day  # noqa: E402
from app.tms import TMSClient, TMSError, TMSRejected  # noqa: E402


def shape(x, depth=0):
    if isinstance(x, dict):
        return {k: shape(v, depth + 1) for k, v in x.items()} if depth < 5 else "{…}"
    if isinstance(x, list):
        return [shape(x[0], depth + 1), f"×{len(x)}"] if x else []
    return type(x).__name__


def main() -> int:
    if len(sys.argv) > 1:
        web = httpx.Client(base_url=sys.argv[1].rstrip("/"), timeout=120)
    else:
        from fastapi.testclient import TestClient
        from app.main import create_app
        web = TestClient(create_app(background=False))
    key = os.getenv("LIVE_CHECK_KEY") or TMSClient.create_tenant("ndr-live-check")
    tms = TMSClient(key)
    first = tms.request("GET", "/v1/ndr", params={"status": "open", "page": 1, "per_page": 50})
    print("GET /v1/ndr", json.dumps(shape(first)))
    rows = tms.rows(first)
    phones = {r["customer"]["phone"] for r in rows}
    print(f"{len(rows)} NDRs on page 1, {len(phones)} different phones, statuses {sorted({str(r.get('status')) for r in rows})}")
    for pin in ("400021", "999999", "40002"):
        try:
            print("pincode", pin, tms.request("GET", f"/v1/pincodes/{pin}"))
        except TMSRejected as exc:
            print("pincode", pin, exc.status, exc.body)
    made = [tms.request("POST", "/v1/sandbox/ndr", body={"reason_code": "CUSTOMER_NOT_REACHABLE", "language": "en", "customer_name": f"Test {i}"}) for i in range(2)]
    print("POST /v1/sandbox/ndr", json.dumps(shape(made[0])))
    found = [re.findall(r'"phone": ?"(\d+)"', json.dumps(m)) for m in made]
    print("test NDRs share one phone:", found[0] == found[1] if all(found) else "not in the response")

    today = clock.now().date()
    tomorrow = next_day(today, "evening", 1).isoformat()
    day = "tomorrow" if tomorrow == (today + timedelta(days=1)).isoformat() else "monday"
    hing, hindi, tamil = (("kal", "कल", "நாளை") if day == "tomorrow" else ("somvar", "सोमवार", "திங்கள்"))
    plan = [
        ("CUSTOMER_NOT_REACHABLE", [f"{day} evening", "yes"], (tomorrow, "evening")),
        ("CUSTOMER_NOT_REACHABLE", [f"{hing} subah bhej do", "haan"], (tomorrow, "morning")),
        ("FUTURE_DELIVERY_REQUESTED", [f"{hindi} शाम को", "हाँ"], (tomorrow, "evening")),
        ("FUTURE_DELIVERY_REQUESTED", [f"{tamil} மாலை", "ஆம்"], (tomorrow, "evening")),
        ("ADDRESS_ISSUE", ["B-17, Green Park Extension, near SBI ATM, 400021", "yes"], ("B-17, Green Park Extension", "SBI ATM", "400021")),
        ("ADDRESS_ISSUE", ["B-17, Green Park Extension, near SBI ATM, 400021", "yes", f"{day} evening", "yes"], ("B-17, Green Park Extension", tomorrow)),
        ("COD_NOT_READY", ["can I pay online?", "yes"], ("prepaid",)),
        ("COD_NOT_READY", ["can I pay online?", "yes", f"{day} evening", "yes"], ("prepaid", tomorrow)),
        ("CUSTOMER_REFUSED", ["I never ordered this", "yes"], ("rto",)),
        ("CUSTOMER_NOT_REACHABLE", ["STOP"], ()),
        ("CUSTOMER_NOT_REACHABLE", ["you useless idiots"], None),
        # wording the rules were not written for
        ("CUSTOMER_REFUSED", ["dukaan se kharid liya maine", "haan"], ("rto",)),
        ("CUSTOMER_REFUSED", ["அனுப்பியவருக்கே கொடுத்துவிடுங்கள்", "ஆம்"], ("rto",)),
        ("COD_NOT_READY", ["स्कैन करके दे दूँगा", "हाँ"], ("prepaid",)),
        ("CUSTOMER_NOT_REACHABLE", ["zzkx qwpl", "1", f"{day} after office hours", "yup"], (tomorrow, "evening")),
    ]
    by_reason: dict[str, list] = {}
    for r in tms.iter_ndrs(background=False) if len({r["reason_code"] for r in rows}) < 5 else rows:
        by_reason.setdefault(r["reason_code"], []).append(r)
    failed = 0
    for reason, turns, want in plan:
        awb = by_reason[reason].pop()["awb"]
        start = web.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": key})
        if start.status_code != 200:
            print("FAIL start", start.status_code, start.text)
            failed += 1
            continue
        cid, reply = start.json()["conversation_id"], []
        for turn in turns:
            res = web.post(f"/api/eval/conversations/{cid}/messages", json={"text": turn})
            reply = res.json().get("messages", res.text)
        try:
            record = tms.shipment(awb)
        except TMSError as exc:
            print("FAIL read back", exc)
            failed += 1
            continue
        text = json.dumps(record, ensure_ascii=False)
        ok = all(w in text.lower() if w in ("rto", "prepaid") else w in text for w in want or ())
        failed += not ok
        print("PASS" if ok else "FAIL", reason, turns, "\n   reply:", reply, "\n   tms:", json.dumps({k: v for k, v in record.items() if k not in ("customer", "address", "items")}, ensure_ascii=False)[:900])
    # Every NDR the sandbox makes for testing has the same phone. A STOP on one must not silence the next.
    said = []
    for ndr, text in ((made[0], "STOP"), (made[1], f"{day} evening")):
        start = web.post("/api/eval/conversations", json={"awb": ndr["awb"], "tms_api_key": key}).json()
        said.append(web.post(f"/api/eval/conversations/{start['conversation_id']}/messages", json={"text": text}).json()["messages"])
    flags = [tms.shipment(n["awb"]).get("opted_out") for n in made]
    ok = all(said) and flags == [True, False]
    failed += not ok
    print("PASS" if ok else "FAIL", "STOP on one test NDR, then a chat on the next\n   replies:", said, "\n   opted_out:", flags)
    total = len(plan) + 1
    print(f"\n{total - failed} of {total} passed")
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
