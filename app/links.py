"""Other failed deliveries linked to this one, so the desk can act on them together.

One step away: the same phone, or the same pincode. Two steps: the pincodes next to it (the
same first five digits). These are plain counts from the database, with no model behind them.
"""
import json
from collections import Counter

from .db import DB

SQL = ("SELECT s.id, s.awb, s.name, s.brand, s.reason, s.pincode, s.phone_hash, s.attempt_no, c.id AS conversation_id, c.status, c.outcome, "
       "(SELECT payload FROM writes w WHERE w.shipment_id = s.id AND w.action = 'reattempt' AND w.status = 'done') AS booked "
       "FROM shipments s LEFT JOIN conversations c ON c.shipment_id = s.id WHERE s.tenant_id = ? AND s.id <> ? AND s.city = ? AND ")


def find_links(db: DB, ship: dict, same_phone_counts: bool = True) -> dict:
    pin = ship["pincode"] or ""
    near = db.all(SQL + "s.pincode LIKE ? ORDER BY s.attempted_at DESC LIMIT 200", (ship["tenant_id"], ship["id"], ship["city"], pin[:5] + "%")) if len(pin) == 6 else []
    if same_phone_counts and ship["phone_hash"]:
        known = {r["id"] for r in near}
        near += [r for r in db.all(SQL.replace("s.city = ? AND ", "") + "s.phone_hash = ? LIMIT 20", (ship["tenant_id"], ship["id"], ship["phone_hash"])) if r["id"] not in known]
    runs: Counter = Counter()
    one, two = [], []
    for r in near:
        same_phone = same_phone_counts and r.pop("phone_hash") == ship["phone_hash"]
        r.pop("phone_hash", None)
        r["link"] = "same customer" if same_phone else "same pincode" if r["pincode"] == pin else "next pincode"
        booked = json.loads(r["booked"]) if r["booked"] else None
        r["booked"] = f"{booked['date']} {booked['slot']}" if booked else None
        if booked:
            runs[(booked["date"], booked["slot"])] += 1
        (two if r["link"] == "next pincode" else one).append(r)
    return {"one_step": one[:8], "one_step_total": len(one), "two_steps": two[:8], "two_steps_total": len(two),
            "reasons": Counter(r["reason"] for r in one + two).most_common(3),
            "runs": [{"date": d, "slot": s, "count": n} for (d, s), n in sorted(runs.items())]}
