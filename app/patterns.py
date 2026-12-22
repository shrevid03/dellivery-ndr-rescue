"""Where deliveries fail more than they should: counts over shipments that share a link.

One hop: shipments with the same pincode, city or brand. No model is trained. A group is only
flagged when its share of one failure reason is far from everyone else's, allowing for the
number of groups compared, so random noise is not reported as a finding.
"""
import math
from collections import Counter, defaultdict

from .db import DB

MIN_SIZE = 15


def find_patterns(db: DB, tenant_id: str) -> dict:
    rows = db.all("SELECT pincode, city, brand, reason FROM shipments WHERE tenant_id = ?", (tenant_id,))
    reasons, n = Counter(r["reason"] for r in rows), len(rows)
    groups: dict[tuple, Counter] = defaultdict(Counter)
    for r in rows:
        for kind in ("pincode", "city", "brand"):
            groups[(kind, r[kind])][r["reason"]] += 1
    tests = [(kind, name, reason, c, sum(counts.values())) for (kind, name), counts in groups.items() if sum(counts.values()) >= MIN_SIZE
             for reason, c in counts.items()]
    found = []
    for kind, name, reason, c, size in tests:
        rest = n - size
        if not rest:
            continue
        usual = (reasons[reason] - c) / rest
        overall = reasons[reason] / n
        spread = math.sqrt(overall * (1 - overall) * (1 / size + 1 / rest)) or 1
        z = (c / size - usual) / spread
        if z > 0 and 0.5 * math.erfc(z / math.sqrt(2)) * len(tests) < 0.05:
            found.append({"kind": kind, "name": name, "reason": reason, "count": c, "total": size,
                          "share": round(100 * c / size), "usual": round(100 * usual), "z": round(z, 1)})
    pins = sorted(((sum(c.values()), name, c.most_common(1)[0][0]) for (kind, name), c in groups.items() if kind == "pincode"), reverse=True)[:6]
    return {"groups": sorted(found, key=lambda g: -g["z"])[:6], "pincodes": [{"pincode": p, "total": t, "top": top} for t, p, top in pins]}
