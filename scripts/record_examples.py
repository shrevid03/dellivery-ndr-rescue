"""Records example chats for the console, so it has something to show while the TMS is down.

  python scripts/record_examples.py        writes app/static/examples.json

The customers, their messages and the clock are made up. Everything else is real: the agent in app/agent.py
answers, and the stand-in TMS from the tests takes the writes. The file holds what the console's own API
returned, so the console draws an example exactly like a live chat. No real NDR data is in it.
"""
import json
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import clock  # noqa: E402
from app.agent import Agent  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import DB  # noqa: E402
from app.main import create_app  # noqa: E402
from app.service import Service  # noqa: E402
from tests.mock_tms import MockTMS  # noqa: E402

NR, AD, FU, RE, CO = "CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "CUSTOMER_REFUSED", "COD_NOT_READY"
# id, name, brand, item, cash, reason, courier remark, language, city, pincode, attempt, hours since failure, customer turns
PEOPLE = [
    ("reschedule", "Rohit Bansal", "boAt", "Headphones", 1499, NR, "Phone switched off, no answer at door", "hinglish", "Jaipur", "302017", 2, 0.3, ["Main ghar pe nahi tha, kal shaam ko bhej do", "Haan sahi hai"]),
    ("address", "Ananya Rao", "Mamaearth", "Skincare set", 899, AD, "Pincode does not match the area", "en", "Bengaluru", "560034", 1, 0.4, ["Sorry, it is B-17, Lake View Road, near City Library, 400099", "560038", "Yes, correct"]),
    ("tamil", "Kavin Murugan", "Snitch", "Shirt", 1299, NR, "No one at home", "ta", "Chennai", "600041", 2, 1, ["நாளை காலை வாருங்கள்", "ஆம், சரி"]),
    ("prepaid", "Meera Joshi", "Sugar Cosmetics", "Lipstick set", 749, CO, "Customer did not have cash", "en", "Pune", "411014", 1, 2, ["Can I pay online instead?", "Yes"]),
    ("outage", "Sunita Verma", "Plum", "Face serum", 649, NR, "Customer not answering", "hi", "Lucknow", "226010", 3, 0.5, ["कल शाम को भेज दीजिए", "हाँ"]),
    ("discount", "Aditya Kulkarni", "Wakefit", "Pillow pair", 2199, RE, "Customer refused, wants lower price", "en", "Mumbai", "400064", 1, 3, ["Give me 10% off and I will take it", "OK fine, come tomorrow evening", "Yes"]),
    ("stop", "Farhan Ali", "The Souled Store", "T-shirt", 599, NR, "Phone not reachable", "en", "Hyderabad", "500034", 1, 4, ["STOP messaging me"]),
    ("person", "Pooja Nair", "Lenskart Lite", "Spectacles", 1850, FU, "Asked to come later", "hinglish", "Kochi", "682020", 3, 0.4, ["kal shaam ko bhej do", "haan", "ek problem hai, mujhe kisi insaan se baat karni hai"]),
    ("p01", "Harsh Vardhan", "Bewakoof", "Hoodie", 999, RE, "Customer refused at the door", "hinglish", "Indore", "452010", 2, 5, ["Mujhe nahi chahiye, wapas bhej do", "haan"]),
    ("p02", "Lakshmi Iyer", "Plum", "Body lotion", 520, AD, "Could not locate house, landmark needed", "ta", "Chennai", "600041", 1, 6, ["12, கோவில் தெரு, நூலகம் அருகில், 600041", "ஆம்"]),
    ("p03", "Gaurav Sethi", "Bombay Shaving Co", "Shaving kit", 1150, CO, "Cash not ready", "hinglish", "Delhi", "110019", 1, 2, ["cash ready rakhunga, kal dopahar aana", "haan"]),
    ("p04", "Neha Kapoor", "Mamaearth", "Shampoo", 430, NR, "No response at door", "en", "Delhi", "110019", 1, 7, ["Tomorrow morning works", "Yes please"]),
    ("p05", "Vikram Chauhan", "boAt", "Smartwatch", 2499, NR, "Phone switched off", "hi", "Lucknow", "226010", 2, 0.4, ["परसों सुबह आइए", "हाँ सही है"]),
    ("p06", "Divya Menon", "Snitch", "Jacket", 2999, AD, "House number missing", "en", "Kochi", "682020", 3, 1, ["Flat 302, Sunrise Apartments", "682020", "Opposite the bakery", "Yes"]),
    ("p07", "Imran Sheikh", "Wakefit", "Mattress protector", 1699, NR, "No one at home", "hinglish", "Hyderabad", "500034", 2, 8, ["You people are useless"]),
    ("p08", "Tanvi Desai", "Lenskart Lite", "Sunglasses", 1250, FU, "Customer asked for later delivery", "en", "Pune", "411014", 1, 9, ["Day after tomorrow evening please", "Yes, correct"]),
    ("p09", "Suresh Pillai", "Plum", "Gift box", 980, RE, "Customer says not ordered", "en", "Bengaluru", "560034", 1, 10, ["I never ordered this", "yes I am sure, send it back"]),
    ("p10", "Ritika Saxena", "Sugar Cosmetics", "Kajal", 399, NR, "Customer not reachable", "hinglish", "Jaipur", "302017", 1, 3, []),
    ("p11", "Manoj Tiwari", "Bewakoof", "Joggers", 850, NR, "Phone switched off", "hi", "Lucknow", "226010", 1, 12, []),
    ("p12", "Sneha Reddy", "Mamaearth", "Baby kit", 1420, CO, "Cash not ready", "en", "Hyderabad", "500034", 2, 5, ["Can I pay by UPI?", "Yes"]),
    ("p13", "Karthik Subramanian", "boAt", "Speaker", 1999, FU, "Wants delivery on another day", "ta", "Chennai", "600041", 1, 4, ["நாளை மாலை", "ஆம்"]),
    ("p14", "Aisha Khan", "The Souled Store", "Backpack", 1799, AD, "Address incomplete", "hinglish", "Mumbai", "400064", 2, 2, ["C-9, Palm Residency, school ke paas, 400064", "haan"]),
    ("desk", "Nikhil Arora", "Bombay Shaving Co", "Trimmer", 2350, FU, "Asked to come later", "en", "Delhi", "110019", 2, 1, ["The last parcel came broken, I want a refund first"]),
]


def main() -> None:
    settings.console_password = ""
    settings.eval_hooks = False
    tms, now = MockTMS(), datetime(2026, 12, 21, 11, 0, tzinfo=clock.IST)
    clock.freeze(now)
    s = Service(DB("sqlite:///:memory:"), tms.client_factory)
    agent, tenant, cids = Agent(s), s.tenant("examples", "main"), {}

    def wait(seconds: float) -> None:
        nonlocal now
        now += timedelta(seconds=seconds)
        clock.freeze(now)

    for i, (key, name, brand, item, cash, reason, remark, lang, city, pin, attempt, hours, _) in enumerate(PEOPLE):
        ndr = tms.add(f"EXAMPLE{i + 1:02}", reason, remark, lang, name=name, brand=brand, city=city)
        ndr.update(attempt_no=attempt, cod_amount=cash, attempted_at=(now - timedelta(hours=hours)).isoformat())
        ndr["address"].update(line1="Address on file", pincode=pin)
        ndr["items"][0]["name"] = item
    for person, ndr in zip(PEOPLE, list(tms.ndrs.values())):
        key, turns = person[0], person[-1]
        conv, _ = agent.start(s.save_ndr(tenant["id"], ndr), "live")
        cids[key] = cid = conv["id"]
        for n, turn in enumerate(turns):
            wait(25)
            if key == "outage" and n == len(turns) - 1:
                tms.fail_next = 10_000
            agent.receive(cid, turn)
            wait(5)
        if key == "outage":  # the TMS comes back, and the worker finishes the saved plan
            wait(90)
            tms.fail_next = 0
            agent.finish_saving(cid)
    wait(60)
    agent.remind(cids["p10"])
    # Nobody answers: one reminder, one call that is missed, then the desk.
    agent.remind(cids["p11"])
    wait(60)
    agent.give_up(cids["p11"])
    wait(60)
    agent.call_action(cids["p11"], "decline")
    # One chat stays unsaved, so the "saving" state can be seen too.
    tms.fail_next = 10_000
    late = tms.add("EXAMPLE99", NR, "No one at home", "en", name="Dev Malhotra", brand="Wakefit", city="Pune")
    late.update(attempt_no=2, cod_amount=1599, attempted_at=(now - timedelta(hours=0.3)).isoformat())
    late["address"].update(line1="Address on file", pincode="411014")
    late["items"][0]["name"] = "Bedsheet"
    conv, _ = agent.start(s.save_ndr(tenant["id"], late), "live")
    cids["saving"] = conv["id"]
    for turn in ("Tomorrow evening please", "Yes"):
        wait(20)
        agent.receive(conv["id"], turn)

    web = TestClient(create_app(s, background=False))
    logging.disable(logging.INFO)
    wait(30)
    web.post(f"/api/console/conversations/{cids['desk']}/takeover")
    web.post(f"/api/console/conversations/{cids['desk']}/send", json={"text": "Hi Nikhil, this is Asha from the Dellivery desk. I am sorry about that parcel. I am passing it to the brand now, and I will write here when they reply."})
    get = lambda path: web.get("/api/console/" + path).json()  # noqa: E731
    names = {cid: key for key, cid in cids.items()}
    rows, chats = get("conversations?limit=300")["conversations"], {}
    for cid, key in names.items():
        d = get("conversations/" + cid)
        d["conversation"].pop("token")
        d["shipment"].pop("tenant_id")
        d["conversation"].pop("tenant_id", None)
        chats[key] = {**d, "links": get(f"conversations/{cid}/links")}
    out = {"recorded": now.date().isoformat(), "metrics": get("metrics"), "patterns": get("patterns"), "conversations": rows, "chats": chats}
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    for cid, key in names.items():
        text = text.replace(cid, "example-" + key)
    text = text.replace('"source":"live"', '"source":"example"')
    (ROOT / "app/static/examples.json").write_text(text + "\n", encoding="utf-8")
    for key, d in chats.items():
        c = d["conversation"]
        print(f"{key:<11}{c['lang']:<9}{c['status']:<10}{c['outcome'] or '-':<16}{c['handoff_reason'] or ''}")
    print(len(text) // 1024, "KB")


if __name__ == "__main__":
    main()
