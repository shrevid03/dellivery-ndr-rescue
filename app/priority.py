"""Which failed delivery to rescue first: a points table, 0 to 100, with a reason for every point.

The points are our judgement, not learned from data. The sandbox does not say which rescued
parcels were finally delivered, so there is nothing honest to fit them to yet. A pilot should
replace them with weights measured on delivery results.

It decides order only. It never decides whether a customer may be contacted: opt-outs and quiet hours do that.
"""
import json
from datetime import datetime

from . import clock
from .db import DB

REASON_POINTS = {
    "COD_NOT_READY": (20, "wants the parcel, needs cash or a payment link"), "FUTURE_DELIVERY_REQUESTED": (20, "wants the parcel on another day"),
    "ADDRESS_ISSUE": (18, "a corrected address can fix it"), "CUSTOMER_NOT_REACHABLE": (12, "not spoken to yet"),
    "CUSTOMER_REFUSED": (5, "refused at the door")}


def age_hours(attempted_at: str) -> float | None:
    try:
        when = datetime.fromisoformat((attempted_at or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=clock.IST)
    return max(0.0, (clock.now() - when).total_seconds() / 3600)


def score(ship: dict, booked_nearby: int = 0) -> dict:
    """{"score": 0 to 100, "parts": [{"points", "of", "why"}]}. The score is always the sum of the parts."""
    parts = []

    def add(points: int, of: int, why: str) -> None:
        parts.append({"points": points, "of": of, "why": why})

    n = ship["attempt_no"] or 1
    add(30 if n >= 3 else 20 if n == 2 else 10, 30, f"{n} failed attempt{'s' if n > 1 else ''}" + (", likely the last chance before return" if n >= 3 else ""))
    age = age_hours(ship["attempted_at"])
    if age is None:
        add(0, 30, "time of failure not known")
    else:
        since = "under an hour" if age < 1 else f"{round(age)} hours" if age < 48 else f"{round(age / 24)} days"
        add(30 if age <= 0.5 else 22 if age <= 6 else 14 if age <= 24 else 6 if age <= 72 else 0, 30, f"failed {since} ago, a recent failure is easier to rescue")
    points, why = REASON_POINTS.get(ship["reason"], (10, "other reason"))
    add(points, 20, why)
    value = ship["cod_amount"] or 0
    add(15 if value >= 2000 else 10 if value >= 1000 else 5 if value >= 500 else 0, 15, f"₹{value:,.0f} to collect" if value else "no cash to collect")
    add(5 if booked_nearby else 0, 5, f"{booked_nearby} already booked in this pincode, so a rider is going there" if booked_nearby else "nothing booked in this pincode yet")
    return {"score": sum(p["points"] for p in parts), "parts": parts}


def bookings_by_pincode(db: DB, tenant_id: str) -> dict[str, int]:
    """Re-attempts the TMS has accepted for today or later. Past days no longer mean a rider is going."""
    today, counts = clock.now().date().isoformat(), {}
    for r in db.all("SELECT s.pincode, w.payload FROM writes w JOIN shipments s ON s.id = w.shipment_id "
                    "WHERE w.tenant_id = ? AND w.action = 'reattempt' AND w.status = 'done'", (tenant_id,)):
        if json.loads(r["payload"]).get("date", "") >= today:
            counts[r["pincode"]] = counts.get(r["pincode"], 0) + 1
    return counts


def rank(db: DB, tenant_id: str, ships: list[dict]) -> list[dict]:
    """Highest score first. Between equals, the newest failure."""
    near = bookings_by_pincode(db, tenant_id)
    newest = sorted(ships, key=lambda s: s["attempted_at"] or "", reverse=True)
    return sorted(newest, key=lambda s: -score(s, near.get(s["pincode"], 0))["score"])
