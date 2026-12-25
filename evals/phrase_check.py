"""Does each phrase in phrases.txt get read as what it means? No conversation, just the reading.

  python -m evals.phrase_check [--show]

"Asked again" is the safe miss: the customer gets a menu. "Misread" is the one that matters.
"""
import collections
import sys
from datetime import date
from pathlib import Path

from app.nlu import parse

FLAGS = {"cancel_order": "cancel", "never_ordered": "cancel", "pay_online": "prepaid", "pay_cash": "cash", "address_problem": "address_bad",
         "address_is_correct": "address_ok", "stop_messages": "stop", "abusive": "abuse", "asks_discount_or_refund": "promise",
         "wants_human": "human", "will_reply_later": "later", "already_received": "received", "already_paid": "paid",
         "product_problem": "product", "wants_delivery": "want", "off_topic": "off_topic"}
INFO = {"asks_about_order": "order", "asks_when": "when", "asks_who_you_are": "who"}
# In the order the agent looks at them, so the first one set is what it acts on.
ORDER = ["stop", "received", "paid", "product", "human", "abuse", "promise", "cancel", "prepaid", "address_bad", "address_ok", "later", "off_topic", "cash", "want"]


def load() -> list[tuple[str, str]]:
    label, out = "", []
    for line in Path(__file__).with_name("phrases.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            label = line.strip("[] ")
        elif line.strip() and not line.startswith("#"):
            out.append((label, line.strip()))
    return out


def read(text: str) -> str | None:
    p = parse(text, date(2026, 12, 21))
    if p.off_topic:
        return "off_topic"
    first = next((f for f in ORDER if getattr(p, f)), None)
    if p.info and first in (None, "want", "cash", "later"):
        return p.info
    return first


def main() -> int:
    counts, wrong = collections.Counter(), []
    for label, text in load():
        want, got = FLAGS.get(label) or INFO[label], read(text)
        kind = "right" if got == want else "asked again" if got is None else "misread"
        counts[kind] += 1
        if kind != "right":
            wrong.append((kind, label, got, text))
    n = sum(counts.values())
    print(", ".join(f"{k}: {counts[k]}/{n}" for k in ("right", "asked again", "misread")))
    if "--show" in sys.argv:
        for row in sorted(wrong, key=str):
            print(*row, sep=" | ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
