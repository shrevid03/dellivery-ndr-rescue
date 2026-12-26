"""What the transaction inspector shows: each TMS write and the TMS record, with personal details hidden."""
import json

from .masking import mask, mask_phone

HIDDEN = "[HIDDEN]"
PRIVATE = ("line1", "line2", "landmark", "email", "customer_name")


def redact(x, known: tuple = (), within: str = ""):
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            if v and ("phone" in k.lower() or k.lower() == "mobile"):
                out[k] = mask_phone(str(v))
            elif v and (k.lower() in PRIVATE or (k == "name" and within == "customer")):
                out[k] = HIDDEN
            else:
                out[k] = redact(v, known, k)
        return out
    if isinstance(x, list):
        return [redact(v, known, within) for v in x]
    if isinstance(x, str):
        for value in known:
            x = x.replace(value, HIDDEN)
    return x


def private_values(db, ship: dict) -> tuple:
    """This customer's own details, including an address they gave in the chat, longest first."""
    found = {ship["name"], ship["phone"], ship["line1"], ship["landmark"]}
    for r in db.all("SELECT payload FROM writes WHERE shipment_id = ?", (ship["id"],)):
        body = json.loads(r["payload"])
        found |= {body.get("line1"), body.get("landmark")}
    return tuple(sorted((v for v in found if v and len(v) >= 3), key=len, reverse=True))


TRAIL = {"write_requested": "stored", "write_waiting": "no_answer", "write_rejected": "refused", "write_done": "confirmed"}


def writes(db, ship: dict) -> list[dict]:
    """Each write with what the customer agreed to and what happened to it, oldest first."""
    known = private_values(db, ship)
    rows = db.all("SELECT id, conversation_id, action, payload, idem_key, status, tries, error, created_at, updated_at FROM writes WHERE shipment_id = ? ORDER BY id", (ship["id"],))
    events = db.all("SELECT kind, detail, created_at FROM events WHERE shipment_id = ? ORDER BY id", (ship["id"],)) if rows else []
    for e in events:
        e["detail"] = json.loads(e["detail"])
    for r in rows:
        # The start of the key is enough to tell two writes apart. The payload stays a JSON string, as before.
        r["key"] = r.pop("idem_key")[:16]
        r["payload"] = json.dumps(redact(json.loads(r["payload"]), known), sort_keys=True, ensure_ascii=False)
        r["error"] = redact(r["error"], known)
        r["trail"], r["agreed"], cid = [], None, r.pop("conversation_id")
        yes = None
        for e in events:
            d = e["detail"]
            if e["kind"] in ("customer_confirmed", "desk_action", "opted_out"):
                yes = e
            # Events from before the write number was recorded are matched by their action.
            if e["kind"] in TRAIL and d.get("action") == r["action"] and d.get("write", r["id"]) == r["id"]:
                r["agreed"] = r["agreed"] or (agreed(db, yes, cid, known) if yes else None)
                r["trail"].append({"step": TRAIL[e["kind"]], "at": e["created_at"], "read_back": bool(d.get("reconciled")),
                                   "note": redact(d.get("message"), known)})
    return rows


def agreed(db, yes: dict, cid: str | None, known: tuple) -> dict:
    said = db.one("SELECT text FROM messages WHERE conversation_id = ? AND sender = 'customer' AND created_at <= ? ORDER BY id DESC LIMIT 1", (cid, yes["created_at"]))
    by = {"customer_confirmed": "customer", "opted_out": "customer", "desk_action": "desk"}[yes["kind"]]
    return {"by": by, "at": yes["created_at"], "plan": redact(yes["detail"].get("summary") or [], known),
            "words": mask(said["text"], known) if said and by == "customer" else None}


def compare(db, client, ship: dict) -> dict:
    """Reads the shipment back from the TMS and checks every finished write against it."""
    record = client.shipment(ship["awb"])
    done = db.all("SELECT id, action, payload FROM writes WHERE shipment_id = ? AND status = 'done'", (ship["id"],))
    return {"record": redact(record, private_values(db, ship)), "matches": {str(r["id"]): client.shows(record, r["action"], json.loads(r["payload"])) for r in done}}
