"""Scripted customers for showing the console with live TMS writes. Not real conversations."""
import threading

from .agent import Agent

SCRIPTS = {
    "CUSTOMER_NOT_REACHABLE": [["Main ghar pe nahi tha, parso subah theek hai", "Haan sahi hai"], ["कल शाम को भेज दीजिए", "हाँ"],
                               ["நாளை காலை வாருங்கள்", "ஆம், சரி"], ["You people are useless"], []],
    "ADDRESS_ISSUE": [["B-17, Green Park Extension, near SBI ATM, 400021", "Yes"], ["Flat 302, Shanti Apartments", "560038", "Reliance Fresh ke paas", "Haan"]],
    "FUTURE_DELIVERY_REQUESTED": [["Day after tomorrow evening please", "Yes, correct"], ["next week", "yes", "evening", "yes"],
                                  ["kal shaam ko bhej do", "haan", "ek problem hai, mujhe kisi insaan se baat karni hai"]],
    "CUSTOMER_REFUSED": [["Discount do toh le lunga", "wapas bhej do", "haan"], ["I never refused it. Come tomorrow evening", "yes"]],
    "COD_NOT_READY": [["Can I pay online?", "Yes"], ["cash ready rakhunga, kal dopahar aana", "haan"]],
}
YES = {"en": "Yes", "hinglish": "Haan", "hi": "हाँ", "ta": "ஆம்"}
_running = threading.Lock()


def play(agent: Agent, tenant_id: str) -> int:
    if not _running.acquire(blocking=False):
        return 0
    jobs = []
    for reason, scripts in SCRIPTS.items():
        ships = agent.s.db.all(
            "SELECT s.* FROM shipments s LEFT JOIN conversations c ON c.shipment_id = s.id WHERE s.tenant_id = ? AND s.reason = ? AND c.id IS NULL "
            "AND lower(s.tms_status) = 'open' ORDER BY s.attempted_at LIMIT ?", (tenant_id, reason, len(scripts)))
        jobs += list(zip(ships, scripts))

    def run():
        try:
            for ship, turns in jobs:
                conv, _ = agent.start(ship, "demo")
                for turn in turns:
                    agent.receive(conv["id"], turn)
                # On some weekdays a script needs one more yes, because its day falls on a Sunday.
                now = agent.s.conv(conv["id"])
                if turns and now["status"] == "active" and now["state"].get("ask") == "confirm":
                    agent.receive(conv["id"], YES[now["lang"]])
        finally:
            _running.release()

    threading.Thread(target=run, daemon=True, name="demo").start()
    return len(jobs)
