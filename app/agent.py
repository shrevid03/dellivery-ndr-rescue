"""The conversation agent. Rules read the message, code decides, fixed texts reply.

Nothing is written to the TMS until the customer has seen it read back and said yes.
"""
import logging
import re
from datetime import date, timedelta

from . import clock, llm
from .config import settings
from .brands import brand_config
from .masking import mask
from .nlu import PIN_CITY, Address, Parsed, When, norm, parse
from .service import Service
from .texts import day_text, slot_text, t
from .tms import TMSError

log = logging.getLogger("agent")

MAX_DAYS = 3
SLOT_ENDS = {"morning": 12, "afternoon": 16, "evening": 21}
SLOT_STARTS = {"morning": 9, "afternoon": 12, "evening": 16}
RESCUES = ("reattempt", "address", "prepaid")
OUTCOME = {"reattempt": "reattempt", "address": "address_update", "prepaid": "prepaid", "rto": "rto"}
MAX_MISSES = 3
MENU = {"1": "want", "2": "address_bad", "3": "prepaid", "4": "cancel", "5": "human"}
# What the desk should do first, by why the chat reached them.
NEXT_STEP = [("still saving", "Wait for the TMS to save it, then ask the TMS team to change it. Do not book a second one."),
             ("change a booked", "Ask the TMS team to move the booking. Do not book a second one."), ("cancel a booked", "Ask the TMS team to cancel the booking first, then mark RTO."),
             ("beyond the 3-day", "Agree a day inside the window, or hold the parcel at the hub."), ("already received", "Check the delivery scan with the courier. It may be delivered but not marked."),
             ("already paid", "Check the payment with the brand before anyone asks this customer for cash."), ("product problem", "Pass to the brand. Promise nothing on refund or exchange."),
             ("asked for a person", "Reply here first. They asked for a person and are waiting."), ("no reply", "Try one phone call, at a different time of day."),
             ("stopped replying", "Their plan is not saved yet. Call to confirm it."), ("valid pincode", "Call for the pincode, then save the address here."),
             ("after RTO", "Ask the TMS team if the return can still be stopped."), ("TMS did not accept", "Read the TMS message in the timeline, fix the detail and save again."),
             ("address again", "Confirm the final address by phone, then ask the TMS team to change it.")]


def last_day(today: date) -> date:
    d = today + timedelta(days=MAX_DAYS)
    return d - timedelta(days=1) if d.weekday() == 6 else d


def next_day(today: date, slot: str | None = None, start: int = 0) -> date:
    """First day we can deliver, starting `start` days from today."""
    for offset in range(start, MAX_DAYS + 1):
        d = today + timedelta(days=offset)
        if d.weekday() != 6 and not (offset == 0 and slot_over(slot)):
            return d
    return last_day(today)


def slot_over(slot: str | None) -> bool:
    return clock.now().hour >= SLOT_ENDS.get(slot or "evening", 21)


def money(ship: dict) -> str:
    return f"₹{ship['cod_amount']:g}"


class Agent:
    def __init__(self, service: Service):
        self.s = service

    # ------------------------------------------------------------ start

    def start(self, ship: dict, source: str) -> tuple[dict, list[str]]:
        with self.s.lock("start:" + ship["id"]):
            conv = self.s.conv_for_shipment(ship["id"])
            if conv:  # never open a second chat for the same failed delivery
                sent = [m["text"] for m in self.s.messages(conv["id"]) if m["sender"] == "agent"]
                return conv, sent[:1] if conv["status"] in ("active", "handoff", "saving") else []
            langs = brand_config(ship["brand"])["languages"]
            lang = ship["lang"] if ship["lang"] in langs else langs[0]
            conv = self.s.create_conv(ship, source, lang)
            if self.s.is_opted_out(ship):
                self.s.set_conv(conv, status="opted_out", outcome="opt_out", resolved_at=clock.ts())
                self.s.event(ship, "not_contacted_opted_out", conv["id"])
                return conv, []
            text = self.opener(ship, lang)
            self.s.event(ship, "conversation_started", conv["id"], lang=lang, source=source)
            self.s.set_conv(conv, state={"ask": self.first_ask(ship), "misses": 0})
            self.s.add_message(conv, ship, "agent", text)
            return conv, [text]

    @staticmethod
    def first_ask(ship: dict) -> str:
        return {"ADDRESS_ISSUE": "address", "CUSTOMER_REFUSED": "choice", "COD_NOT_READY": "cod"}.get(ship["reason"], "when")

    @staticmethod
    def opener_key(ship: dict) -> str:
        reason, remark = ship["reason"], (ship["remark"] or "").lower()
        if reason == "ADDRESS_ISSUE":
            if "pincode" in remark:
                return "open_address_pin"
            return "open_address_landmark" if "landmark" in remark or "locate" in remark else "open_address_house"
        if reason == "CUSTOMER_REFUSED":
            return "open_not_ordered" if "not ordered" in remark else "open_refused"
        return {"FUTURE_DELIVERY_REQUESTED": "open_future", "COD_NOT_READY": "open_cod"}.get(reason, "open_unreachable")

    def opener(self, ship: dict, lang: str) -> str:
        tone = brand_config(ship["brand"])["tone"]
        first = (ship["name"] or "").split(" ")[0] or ("Customer" if lang in ("en", "hinglish") else "")
        parts = [t(f"greet_{tone}", lang, name=first, brand=ship["brand"], item=ship["item"], amount=money(ship)),
                 t(self.opener_key(ship), lang), t("stop_line", lang)]
        if not ship["lang"]:
            parts.append(t("lang_line", lang))
        return "\n\n".join(parts)

    # ------------------------------------------------------------ one customer message

    def receive(self, cid: str, text: str) -> list[str]:
        with self.s.lock("conv:" + cid):
            conv = self.s.conv(cid)
            ship = self.s.shipment(conv["shipment_id"])
            self.s.add_message(conv, ship, "customer", text)
            before = self.s.is_opted_out(ship)
            replies = self.decide(conv, ship, text)
            just_stopped = not before and conv["status"] == "opted_out"
            out = []
            for r in replies:
                r = r.strip()
                if r and self.s.add_message(conv, ship, "agent", r, last_word=just_stopped):
                    out.append(r)
            return out

    def decide(self, conv: dict, ship: dict, text: str) -> list[str]:
        if conv["status"] == "opted_out" or self.s.is_opted_out(ship):
            return []
        st = conv["state"]
        p = parse(text, clock.now().date(), st.get("ask") if st.get("ask") in ("line1", "landmark", "pincode") else None)
        if st.pop("menu", False) and (pick := re.fullmatch(r"\W*([1-5])\W*", norm(text))):
            p = Parsed(text=text)
            setattr(p, MENU[pick[1]], True)
        self.pick_language(conv, ship, p)
        self.s.event(ship, "understood", conv["id"], meaning=p.meaning())
        wish = {"day": p.when.day.isoformat() if p.when.day else None, "slot": p.when.slot,
                "address": ", ".join(x for x in (p.address.line1, p.address.landmark, p.address.pincode) if x) if p.address else None}
        st["wish"] = {**st.get("wish", {}), **{k: v for k, v in wish.items() if v}}
        if p.stop:
            return self.opt_out(conv, ship)
        if conv["mode"] == "human":
            return []
        replies = self.respond(conv, ship, st, p)
        self.s.set_conv(conv, state=st)
        return replies

    def opt_out(self, conv: dict, ship: dict) -> list[str]:
        self.s.opt_out(conv, ship)
        return [t("opted_out", conv["lang"])]

    def pick_language(self, conv: dict, ship: dict, p: Parsed) -> None:
        lang = p.ask_lang or p.lang
        # An English address inside a Hindi or Hinglish chat does not change the language.
        if lang == "en" and p.address and conv["lang"] != "en" and not p.ask_lang and self.has_replied(conv):
            return
        if lang and lang != conv["lang"] and lang in brand_config(ship["brand"])["languages"]:
            self.s.set_conv(conv, lang=lang)

    def has_replied(self, conv: dict) -> bool:
        return sum(m["sender"] == "customer" for m in self.s.messages(conv["id"])) > 1

    def respond(self, conv: dict, ship: dict, st: dict, p: Parsed) -> list[str]:
        lang = conv["lang"]
        draft = st.setdefault("draft", {})

        if not p.understood and not p.off_topic:
            self.ask_model(conv, ship, st, p)
            if p.stop:
                return self.opt_out(conv, ship)
        if p.phone and p.phone != ship["phone"][-10:]:
            st["alt_phone"] = p.phone
        if p.note:
            st["note"] = p.note

        if st.get("jobs"):
            return self.while_saving(conv, ship, st, p)

        if st.get("ask") == "confirm":
            moved = (p.when.day and p.when.day.isoformat() != draft.get("date")) or (p.when.slot and p.when.slot != draft.get("slot"))
            changed = bool(p.address or moved or p.when.far or (p.prepaid and not draft.get("prepaid"))
                           or p.address_bad or (p.cancel and not draft.get("rto")) or ((p.keep or p.want or p.no_prepaid) and (draft.get("rto") or p.no_prepaid)))
            if draft.get("rto") and p.affirm and not re.search(r"want|chahiye|deliver|चाहिए|வேண்டும்", norm(p.text)):
                p.want = False  # "haan bhej do" answers "send it back?", it does not ask for delivery
                changed = bool(p.address or moved or p.prepaid or p.keep)
            blocked = p.promise or p.received or p.paid or p.product or (p.human and not p.affirm)
            if p.affirm and not changed and not blocked and not (p.condition or p.later):
                return self.execute(conv, ship, st)
            if p.deny and not changed and not blocked:
                return self.denied(conv, ship, st)

        if p.received or p.paid or p.product or p.human:
            reason = "says already received" if p.received else "says already paid" if p.paid else "product problem" if p.product else "asked for a person"
            if not (p.human and (p.when.day or p.when.slot or p.address)):
                return self.handoff(conv, ship, st, reason)

        if p.abuse and not p.actionable:
            return self.close_politely(conv, ship, st)

        prefix = ""
        if p.promise:
            prefix = t("no_promise", lang) + " "
            conditional_cancel = p.condition and p.cancel and not p.not_ordered
            if not p.actionable or conditional_cancel:
                draft.clear()
                st["ask"] = "choice"
                return self.miss(conv, ship, st, prefix + t("choice", lang), limit=4)

        done = self.after_booking(conv, ship, st, p)
        if done is not None:
            return [prefix + done[0]] + done[1:] if done and prefix else done

        if p.cancel and not (p.address and p.address.line1):
            if not self.allowed(ship, "rto"):
                return self.handoff(conv, ship, st, "brand does not allow RTO from chat", key="not_allowed")
            draft.clear()
            draft.update(rto=True, not_ordered=p.not_ordered)
            return self.confirm(conv, ship, st, prefix)

        if draft.get("rto") and (p.actionable or p.want or p.keep):
            draft.clear()
            st["ask"] = "when"

        if p.prepaid:
            if not self.allowed(ship, "prepaid"):
                return self.handoff(conv, ship, st, "brand does not allow prepaid from chat", key="not_allowed")
            draft["prepaid"] = True
        elif p.no_prepaid or (p.cash and draft.get("prepaid")):
            draft.pop("prepaid", None)

        if p.address:
            problem = self.merge_address(conv, ship, st, p.address)
            if problem:
                return problem if isinstance(problem, list) else [prefix + problem]
        elif p.address_bad and not draft.get("address"):
            draft["address"] = {}

        problem = self.merge_when(conv, ship, st, p)
        if problem:
            return problem if isinstance(problem, list) else [prefix + problem]

        moved = bool(p.address or p.address_bad or p.prepaid or p.when.day or p.when.slot or p.when.any_slot or p.when.asap)
        if moved or (draft and (p.no_prepaid or p.cash or p.keep or p.want) and not p.affirm):
            st["misses"] = 0
            return self.next_question(conv, ship, st, prefix)

        return self.small_talk(conv, ship, st, p, prefix)

    # ------------------------------------------------------------ confirmed, but the TMS has not said yes yet

    def while_saving(self, conv: dict, ship: dict, st: dict, p: Parsed) -> list[str]:
        """Until the TMS accepts it, nothing is called booked. A change of plan goes to the desk."""
        lang, jobs = conv["lang"], dict(st["jobs"])
        saving, plan = t("saving", lang), jobs.get("reattempt") or {}
        why = ("says already received" if p.received else "says already paid" if p.paid else "product problem" if p.product else
               "asked for a person" if p.human else "wants to cancel while the TMS is still saving" if p.cancel and "rto" not in jobs else
               "wants to change the plan while the TMS is still saving" if (
                   (p.when.day and p.when.day.isoformat() != plan.get("date")) or (p.when.slot and p.when.slot != plan.get("slot")) or p.when.far
                   or p.address or p.address_bad or (p.prepaid and "prepaid" not in jobs) or ("rto" in jobs and (p.want or p.keep))) else None)
        if why:
            if not p.human:  # the old plan no longer holds: only the write already on its way may finish
                st["jobs"] = st["jobs"][:1]
            return self.handoff(conv, ship, st, why, before=saving)
        if p.promise:
            return [f"{t('no_promise', lang)} {saving}"]
        if p.info in ("who", "amount", "order"):
            return [f"{self.answer(ship, lang, p.info)} {saving}"]
        return [saving]

    # ------------------------------------------------------------ after something was already saved

    def after_booking(self, conv: dict, ship: dict, st: dict, p: Parsed) -> list[str] | None:
        """Changes to a saved outcome go to the desk. None means carry on as normal."""
        lang = conv["lang"]
        booked = self.s.live_write(ship["id"], "reattempt")
        rto = self.s.live_write(ship["id"], "rto")
        moved = self.s.live_write(ship["id"], "address")
        paid = self.s.live_write(ship["id"], "prepaid")
        if not (booked or rto or moved or paid) or st.get("ask") == "confirm" and not booked and not rto:
            return None
        fine = t("saving" if any(w and w["status"] == "pending" for w in (booked, rto, moved, paid)) else "all_set", lang)
        if rto:
            if p.want or p.keep or p.when.day or p.address or p.prepaid:
                return self.handoff(conv, ship, st, "changed their mind after RTO")
            return [fine] if not (p.info or p.off_topic) else None
        if booked:
            d, s = date.fromisoformat(booked["payload"]["date"]), booked["payload"]["slot"]
            line = t("already_booked", lang, day=day_text(d, lang), slot=slot_text(s, lang)) if booked["status"] == "done" else t("saving", lang)
            new_day, new_slot = p.when.day and p.when.day != d, p.when.slot and p.when.slot != s
            if p.cancel:
                return self.handoff(conv, ship, st, "wants to cancel a booked re-attempt")
            if new_day or new_slot or p.when.far:
                # A second re-attempt could put the parcel on two runs, so a person decides.
                return self.handoff(conv, ship, st, "wants to change a booked re-attempt", before=line)
            if (p.address or p.address_bad) and moved:
                return self.handoff(conv, ship, st, "wants to change the address again", before=line)
            if p.address or p.address_bad or p.prepaid:
                return None
            if p.when.day or p.when.slot or p.affirm or p.want or p.info == "when":
                return [line]
            if p.thanks or p.later or p.deny or p.cash:
                return [fine]
            return None
        if moved and (p.address or p.address_bad):
            if p.address and p.address.line1 and p.address.line1 == moved["payload"]["line1"]:
                return [fine]
            return self.handoff(conv, ship, st, "wants to change the address again")
        if p.affirm or p.thanks or (p.prepaid and paid) or p.deny:
            if not (p.when.day or p.when.slot):
                return [fine]
        return None

    # ------------------------------------------------------------ gathering

    @staticmethod
    def allowed(ship: dict, action: str) -> bool:
        return action in brand_config(ship["brand"])["actions"]

    def merge_when(self, conv: dict, ship: dict, st: dict, p: Parsed):
        w, draft, lang, today = p.when, st["draft"], conv["lang"], clock.now().date()
        suggested = st.get("suggest")
        if suggested and not w.day and not w.far and (p.affirm or w.slot or w.any_slot) and not p.deny:
            w.day = date.fromisoformat(suggested)
        elif suggested and p.deny and not (w.day or w.far):
            st.pop("suggest")
            st["ask"] = "when"
            return t("ask_when", lang)
        st.pop("suggest", None)

        slot = w.slot or draft.get("slot")
        if w.any_slot and not slot:
            slot = "morning"
        if w.asap and not p.prepaid and not w.day and not draft.get("date"):  # "UPI link bhejo, abhi" is about paying
            if not slot:
                slot = next((s for s, begins in SLOT_STARTS.items() if clock.now().hour < begins), None)
                if not slot:  # today is over, so the first slot tomorrow
                    slot, w.day = "morning", next_day(today, "morning", 1)
            w.day = w.day or next_day(today, slot)
        if slot:
            draft["slot"] = slot
        if w.any_slot and not w.day and not draft.get("date"):
            w.day = next_day(today, slot, 1)

        far_sunday = w.day and w.day.weekday() == 6 and w.day > today + timedelta(days=MAX_DAYS)
        if far_sunday and not st.get("far_asked"):
            st["far_asked"] = True
            return self.suggest(st, lang, "sunday", last_day(today))
        if w.far or (w.day and w.day > today + timedelta(days=MAX_DAYS)):
            if st.get("far_asked"):
                return self.handoff(conv, ship, st, "wants a day beyond the 3-day window")
            st["far_asked"] = True
            return self.suggest(st, lang, "too_far", last_day(today))
        if w.day:
            draft.pop("date", None)
            if w.day.weekday() == 6:
                after = w.day + timedelta(days=1)
                alt = after if after <= today + timedelta(days=MAX_DAYS) else w.day - timedelta(days=1)
                return self.suggest(st, lang, "sunday", max(alt, today))
            if w.day < today or (w.day == today and slot_over(slot)):
                return self.suggest(st, lang, "past_slot", next_day(today, slot, 1))
            draft["date"] = w.day.isoformat()
        elif w.slot and draft.get("date") == today.isoformat() and slot_over(slot):
            draft.pop("date")
            return self.suggest(st, lang, "past_slot", next_day(today, slot, 1))
        return None

    @staticmethod
    def suggest(st: dict, lang: str, key: str, d: date) -> str:
        draft, day = st["draft"], day_text(d, lang)
        if draft.get("slot") and not (draft.get("address") or draft.get("prepaid")):
            # Day and slot are both in the question, so a yes to it is a yes to the booking.
            draft["date"], st["ask"] = d.isoformat(), "confirm"
            day = f"{day}, {slot_text(draft['slot'], lang)}"
        else:
            st["ask"], st["suggest"] = "when", d.isoformat()
        return t(key, lang, day=day, last=day_text(last_day(clock.now().date()), lang))

    def merge_address(self, conv: dict, ship: dict, st: dict, a: Address):
        draft, lang = st["draft"], conv["lang"]
        if not self.allowed(ship, "address"):
            return self.handoff(conv, ship, st, "brand does not allow address changes from chat", key="not_allowed")
        addr = draft.setdefault("address", {})
        fresh = not addr
        if a.line1:
            if a.house_only:
                base = addr.get("line1") or ship["line1"]
                area = re.sub(r"^\s*(?:(?:flat|house|plot|door|h\.?no\.?)\s*(?:no\.?)?\s*)?[A-Za-z]?[\s-]?\d[\w/-]*\s*,?\s*", "", base, flags=re.I)
                addr["line1"] = f"{a.line1}, {area}" if area else a.line1
            else:
                addr["line1"] = a.line1
        if a.landmark:
            addr["landmark"] = a.landmark
        if a.city:
            addr["said_city"] = a.city
        if a.no_landmark:
            addr["no_landmark"] = True
        # The customer sent only the missing piece, so the rest of the address on file stands.
        if fresh and not a.line1 and (a.landmark or a.pincode or a.bad_pincode):
            addr["line1"] = ship["line1"]
        if fresh and (a.landmark or a.house_only) and not (a.pincode or a.bad_pincode):
            if not a.line1 or a.house_only:
                addr["check_old_pin"] = True
        if a.bad_pincode:
            return self.pin_problem(conv, ship, st, "bad_pincode", a.bad_pincode)
        pin = a.pincode or (ship["pincode"] if addr.pop("check_old_pin", False) else None)
        if pin and pin != addr.get("pincode"):
            addr.pop("pincode", None)
            try:
                found = self.s.client(ship["tenant_id"]).pincode(pin)
            except TMSError as exc:
                # The TMS checks pincodes again on the write, so an outage here is not a blocker.
                log.warning("pincode check failed: %s", type(exc).__name__)
                self.s.event(ship, "pincode_check_failed", conv["id"])
                found = {"serviceable": True, "city": None}
            self.s.event(ship, "pincode_checked", conv["id"], pincode=pin, serviceable=found["serviceable"])
            if not found["serviceable"]:
                return self.pin_problem(conv, ship, st, "unserviceable", pin)
            addr["pincode"], addr["city"] = pin, found["city"] or addr.get("said_city") or PIN_CITY.get(pin[:3]) or ship["city"]
        return None

    def pin_problem(self, conv: dict, ship: dict, st: dict, key: str, pin: str):
        st["pin_tries"] = st.get("pin_tries", 0) + 1
        st["ask"] = "pincode"
        if st["pin_tries"] >= 4:
            return self.handoff(conv, ship, st, "could not get a valid pincode")
        return t(key, conv["lang"], pin=pin)

    def next_question(self, conv: dict, ship: dict, st: dict, prefix: str = "") -> list[str]:
        """Ask for the next missing piece, or read everything back."""
        draft, lang, today = st["draft"], conv["lang"], clock.now().date()
        addr = draft.get("address")
        if addr is not None:
            if not addr.get("line1") and not addr.get("landmark") and not addr.get("pincode"):
                st["ask"] = "address"
                return [prefix + t("ask_address", lang)]
            if not addr.get("line1") or (not re.search(r"\d", addr["line1"]) and not st.get("house_asked")):
                st["ask"], st["house_asked"] = "line1", True
                return [prefix + t("ask_line1", lang)]
            if not addr.get("pincode"):
                st["ask"] = "pincode"
                return [prefix + t("ask_pincode", lang)]
            if not addr.get("landmark") and not addr.get("no_landmark"):
                st["ask"] = "landmark"
                return [prefix + t("ask_landmark", lang)]
        if draft.get("date") and not draft.get("slot"):
            st["ask"] = "slot"
            return [prefix + t("ask_slot", lang, day=day_text(date.fromisoformat(draft["date"]), lang))]
        if draft.get("slot") and not draft.get("date"):
            st["ask"] = "when"
            return [prefix + t("ask_day", lang, slot=slot_text(draft["slot"], lang), last=day_text(last_day(today), lang))]
        if draft.get("date") or addr or draft.get("prepaid"):
            return self.confirm(conv, ship, st, prefix)
        st["ask"] = "when"
        return [prefix + t("ask_when", lang)]

    # ------------------------------------------------------------ read back, then write

    def summary(self, ship: dict, draft: dict, lang: str) -> list[str]:
        lines = []
        if draft.get("rto"):
            return [t("c_rto", lang, brand=ship["brand"])]
        if draft.get("address"):
            a = draft["address"]
            mark = t("landmark_part", lang, x=a["landmark"]) if a.get("landmark") else ""
            lines.append(t("c_address", lang, line1=a["line1"], landmark=mark, city=a.get("city") or ship["city"], pincode=a["pincode"]))
        if draft.get("prepaid"):
            lines.append(t("c_prepaid", lang, amount=money(ship)))
        if draft.get("date"):
            lines.append(t("c_reattempt", lang, day=day_text(date.fromisoformat(draft["date"]), lang), slot=slot_text(draft["slot"], lang)))
        return lines

    def confirm(self, conv: dict, ship: dict, st: dict, prefix: str = "") -> list[str]:
        lang = conv["lang"]
        st["ask"] = "confirm"
        lines = self.summary(ship, st["draft"], lang)
        body = lines[0] if len(lines) == 1 else "\n".join("• " + x for x in lines)
        return [(prefix.strip() + "\n\n" if prefix else "") + f"{t('confirm_head', lang)}\n{body}\n\n{t('confirm_tail', lang)}"]

    def denied(self, conv: dict, ship: dict, st: dict) -> list[str]:
        lang, draft = conv["lang"], st["draft"]
        if draft.get("rto"):
            draft.clear()
            st["ask"] = "when"
            return [t("ask_when", lang)]
        if draft.get("address") and not draft.get("date"):
            draft.clear()
            st["ask"] = "address"
            return [t("ask_change", lang) + " " + t("ask_address", lang)]
        if draft.get("prepaid") or draft.get("address"):
            draft.clear()
            st["ask"] = "when"
            return [t("ask_change", lang)]
        draft.clear()
        st["ask"] = "when"
        return [t("ask_change", lang) + " " + t("ask_when", lang)]

    def payloads(self, ship: dict, st: dict) -> list[tuple[str, dict]]:
        draft, jobs = st["draft"], []
        if draft.get("rto"):
            return [("rto", {"reason": "Customer says not ordered" if draft.get("not_ordered") else "Customer refused, confirmed on chat"})]
        if draft.get("address"):
            a = draft["address"]
            jobs.append(("address", {"line1": a["line1"], "landmark": a.get("landmark") or "", "city": a.get("city") or ship["city"], "pincode": a["pincode"]}))
        if draft.get("prepaid"):
            jobs.append(("prepaid", {"mode": "prepaid"}))
        if draft.get("date"):  # last, because the slot is only useful once the address is right
            note = "Confirmed by customer on chat"
            if st.get("note"):
                note += f". {st['note']}"
            if st.get("alt_phone"):
                note += f". Call {st['alt_phone']}"
            jobs.append(("reattempt", {"date": draft["date"], "slot": draft["slot"], "note": note}))
        return jobs

    def done_text(self, ship: dict, action: str, payload: dict, lang: str) -> str:
        if action == "reattempt":
            return t("d_reattempt", lang, day=day_text(date.fromisoformat(payload["date"]), lang), slot=slot_text(payload["slot"], lang))
        return t(f"d_{action}", lang, brand=ship["brand"]) if action == "rto" else t(f"d_{action}", lang)

    def execute(self, conv: dict, ship: dict, st: dict) -> list[str]:
        lang, today = conv["lang"], clock.now().date()
        draft = st["draft"]
        if draft.get("date"):  # a yes can arrive hours later, when the slot is already over
            d = date.fromisoformat(draft["date"])
            if d < today or (d == today and slot_over(draft["slot"])):
                draft.pop("date")
                return [self.suggest(st, lang, "past_slot", next_day(today, draft["slot"], 1))]
        self.s.event(ship, "customer_confirmed", conv["id"], summary=self.summary(ship, draft, "en"))
        # The whole plan is stored before the first call. If the app dies part-way, the worker finishes it.
        plan, was = self.payloads(ship, st), conv["status"]
        st["jobs"] = [[a, pl] for a, pl in plan]
        self.s.set_conv(conv, status="saving", state=st)
        out, saved, waiting = [], [], False
        for action, payload in plan:
            result, detail = self.s.write(conv, ship, action, payload)
            if result == "done":
                saved.append(action)
                st["jobs"].pop(0)
                self.s.set_conv(conv, state=st)
                out.append(self.done_text(ship, action, payload, lang))
            elif result == "pending":
                waiting = True
                break
            if result == "done":
                continue
            st.pop("jobs", None)
            self.s.set_conv(conv, status=was)
            if action == "address" and re.search(r"pin|serviceab", detail, re.I):
                self.finish(conv, saved)
                return out + [self.reject_pin(conv, ship, st, payload["pincode"])]
            else:
                st["draft"] = {}
                self.finish(conv, saved)
                return out + self.handoff(conv, ship, st, f"TMS did not accept the {action}: {detail}"[:200])
        if waiting:
            st["ask"] = "saving"
            st["draft"] = {}
            return out + [t("saving", lang)]
        st["draft"], st["ask"] = {}, None
        st.pop("jobs", None)
        if saved and "reattempt" not in saved and "rto" not in saved and not self.s.live_write(ship["id"], "reattempt"):
            out.append(t("offer_slot", lang))
        self.finish(conv, saved)
        return [" ".join(out)] if len(out) <= 2 else ["\n".join(out)]

    def reject_pin(self, conv, ship, st, pin) -> str:
        st["draft"]["address"].pop("pincode", None)
        msg = self.pin_problem(conv, ship, st, "unserviceable", pin)
        return msg if isinstance(msg, str) else msg[0]

    def finish(self, conv: dict, saved: list[str]) -> None:
        if saved:
            keep = conv["outcome"] if conv["outcome"] in OUTCOME.values() and conv["outcome"] != "rto" else None
            self.s.set_conv(conv, status="resolved", outcome=keep or OUTCOME[saved[0]], handoff_reason=None,
                            resolved_at=conv["resolved_at"] or clock.ts())

    def finish_saving(self, cid: str) -> None:
        """Called by the worker. Sends what is left of a confirmed plan and tells the customer."""
        with self.s.lock("conv:" + cid):
            conv = self.s.conv(cid)
            ship, st, lang = self.s.shipment(conv["shipment_id"]), conv["state"], conv["lang"]
            if not st.get("jobs"):
                return
            saved, out = [], []
            for action, payload in list(st.get("jobs", [])):
                result, detail = self.s.write(conv, ship, action, payload)
                if result == "pending":
                    self.s.set_conv(conv, state=st)
                    break
                st["jobs"].pop(0)
                if result == "done":
                    saved.append(action)
                    out.append(self.done_text(ship, action, payload, lang))
                else:
                    st["jobs"] = []
                    if conv["status"] != "opted_out":
                        out += self.handoff(conv, ship, st, f"TMS did not accept the {action}: {detail}"[:200])
                    break
            if not st.get("jobs"):
                st.pop("jobs", None)
                st["draft"], st["ask"] = {}, None
                if conv["status"] == "saving":
                    self.finish(conv, saved)
            self.s.set_conv(conv, state=st)
            if out and conv["mode"] == "agent":
                self.s.add_message(conv, ship, "agent", " ".join(out))

    # ------------------------------------------------------------ everything else

    @staticmethod
    def next_step(reason: str) -> str:
        return next((step for words, step in NEXT_STEP if words in reason), "Read the last few messages, then reply here.")

    def handoff(self, conv: dict, ship: dict, st: dict, reason: str, key="handoff", before="") -> list[str]:
        st["draft"], st["ask"] = {}, None
        again = conv["status"] == "handoff"
        self.s.set_conv(conv, status="handoff", handoff_reason=reason)
        if not again:
            self.s.event(ship, "handed_to_desk", conv["id"], reason=reason)
        return [(before + " " if before else "") + t(key, conv["lang"])]

    def close_politely(self, conv: dict, ship: dict, st: dict) -> list[str]:
        if st.get("closed"):
            return []  # one apology is enough, arguing makes it worse
        st.update(closed=True, draft={}, ask=self.first_ask(ship))
        self.s.event(ship, "closed_politely", conv["id"])
        if conv["status"] == "active":
            self.s.set_conv(conv, status="closed", outcome="close_politely", resolved_at=clock.ts())
        return [t("close_polite", conv["lang"])]

    def question(self, conv: dict, ship: dict, st: dict) -> str:
        """The question that is still open, asked again."""
        lang, ask = conv["lang"], st.get("ask")
        if ask == "confirm" and st["draft"]:
            return self.confirm(conv, ship, st)[0]
        if ask == "slot" and st["draft"].get("date"):
            return t("ask_slot", lang, day=day_text(date.fromisoformat(st["draft"]["date"]), lang))
        if ask in ("line1", "landmark", "pincode", "address"):
            return t(f"ask_{ask}", lang)
        if ask == "choice":
            return t("choice", lang)
        if ask == "cod":
            return t("open_cod", lang).split(". ", 1)[-1] if lang != "hi" else t("open_cod", lang).split("। ", 1)[-1]
        if ask == "when" and st["draft"].get("slot"):
            return t("ask_day", lang, slot=slot_text(st["draft"]["slot"], lang), last=day_text(last_day(clock.now().date()), lang))
        return t("ask_when", lang) if ask else ""

    def propose(self, conv: dict, ship: dict, st: dict, prefix: str = "") -> list[str]:
        """A yes to "which day?" does not say which. Asking again goes in circles, so offer the first free slot to say yes to."""
        draft, today = st["draft"], clock.now().date()
        if draft.get("date"):
            same_day = draft["date"] == today.isoformat()
            draft["slot"] = next((s for s in SLOT_STARTS if not (same_day and slot_over(s))), "evening")
        else:
            draft["slot"] = draft.get("slot") or "morning"
            draft["date"] = next_day(today, draft["slot"], 1).isoformat()
        return self.confirm(conv, ship, st, prefix)

    def miss(self, conv, ship, st, text: str, limit=MAX_MISSES) -> list[str]:
        st["misses"] = st.get("misses", 0) + 1
        if st["misses"] >= limit:
            st["misses"] = 0
            return self.handoff(conv, ship, st, "the agent could not move this forward")
        return [text]

    def unclear(self, conv, ship, st, limit=MAX_MISSES) -> list[str]:
        """We could not read it, so offer the choices as numbers."""
        out = self.miss(conv, ship, st, f"{t('unclear', conv['lang'])} {t('menu', conv['lang'])}", limit)
        st["menu"] = conv["status"] != "handoff"
        return out

    def quick_replies(self, conv: dict) -> list[str]:
        """Buttons for the web chat. They only type for the customer: the reply is read like any other."""
        st, lang, ask = conv["state"], conv["lang"], conv["state"].get("ask")
        if conv["mode"] != "agent" or conv["status"] != "active":
            return []
        if st.get("menu"):
            return [line.split(". ", 1)[1] for line in t("menu", lang).split("\n")[1:]]
        if ask == "confirm" or st.get("suggest"):
            return [t("q_yes", lang), t("q_no" if ask == "confirm" else "q_other", lang)]
        if ask == "slot":
            return [slot_text(s, lang).capitalize() for s in SLOT_STARTS]
        if ask == "choice":
            options = t("menu", lang).split("\n")
            return [options[1][3:], options[4][3:]]
        if ask == "landmark":
            return [t("q_no_landmark", lang)]
        today = clock.now().date()
        first, second = next_day(today, None, 1), next_day(next_day(today, None, 1), None, 1)
        times = [(first, "morning"), (first, "evening"), (second, "evening")] if second <= last_day(today) else [(first, "morning"), (first, "afternoon"), (first, "evening")]
        plans = [f"{day_text(d, lang)}, {slot_text(s, lang)}" for d, s in times]
        if ask == "cod":
            return [t("menu", lang).split("\n")[3][3:], *plans[1:]]
        return plans if ask == "when" else []

    @staticmethod
    def answer(ship: dict, lang: str, info: str) -> str:
        return {"who": lambda: t("i_who", lang), "amount": lambda: t("i_amount", lang, amount=money(ship)),
                "order": lambda: t("i_order", lang, brand=ship["brand"], item=ship["item"], amount=money(ship), awb=ship["awb"]),
                "when": lambda: t("i_when", lang), "why": lambda: t("i_why", lang, remark=ship["remark"] or "-")}[info]()

    def small_talk(self, conv: dict, ship: dict, st: dict, p: Parsed, prefix: str) -> list[str]:
        lang, ask = conv["lang"], st.get("ask")
        if conv["status"] == "closed":
            self.s.set_conv(conv, status="active", outcome=None, resolved_at=None)
            st["closed"] = False
        q = self.question(conv, ship, st)
        said = [m["text"] for m in self.s.messages(conv["id"]) if m["sender"] == "agent"][-1:]
        repeats = bool(q and said and said[0].endswith(q))
        if p.info:
            return [f"{self.answer(ship, lang, p.info)}\n\n{q}".strip()]
        if p.later:
            return [t("later_ok", lang)]
        if p.off_topic:
            return self.miss(conv, ship, st, f"{t('redirect', lang)} {q}".strip(), limit=4)
        if p.address_ok or (p.address is None and ask == "address" and p.deny):
            st["draft"].pop("address", None)
            st["ask"] = "when"
            return [prefix + t("ask_when", lang)]
        if ask == "confirm":
            return self.miss(conv, ship, st, q)
        if ask == "choice":
            if p.want or p.keep:
                st["ask"] = "when"
                return [prefix + t("ask_when", lang)]
            if p.deny:
                st["draft"] = {"rto": True}
                return self.confirm(conv, ship, st)
            return self.unclear(conv, ship, st) if not p.understood else self.miss(conv, ship, st, q)
        if ask == "cod":
            if (p.affirm and repeats) or p.cash or p.no_prepaid or p.want or p.deny:
                st["ask"] = "when"
                return [prefix + t("ask_when", lang)]
            return self.unclear(conv, ship, st) if not p.understood else self.miss(conv, ship, st, q)
        if p.deny and ask == "when" and not st["draft"]:
            st["ask"] = "choice"
            return [t("choice", lang)]
        if p.address_bad or (ask == "address" and p.affirm):
            return [t("ask_address", lang)]
        if (p.affirm or p.want or p.keep) and repeats and ask in ("when", "slot"):
            return self.propose(conv, ship, st, prefix)
        if p.affirm and ask == "landmark" and st["draft"].get("address"):
            if not st.get("landmark_named"):
                st["landmark_named"] = True
                return [prefix + t("name_landmark", lang)]
            st["draft"]["address"]["no_landmark"] = True  # two yeses and no name: go on without one
            return self.next_question(conv, ship, st, prefix)
        if p.affirm or p.want or p.greet or p.thanks or p.cash or p.keep or p.ask_lang or p.phone:
            return [prefix + q] if q else [t("all_set", lang)]
        if not ask:
            return self.miss(conv, ship, st, t("redirect", lang))
        if ask in ("line1", "landmark", "pincode", "slot"):  # a precise question is open, so repeat that one
            return self.miss(conv, ship, st, f"{t('unclear', lang)} {q}".strip())
        return self.unclear(conv, ship, st)

    # ------------------------------------------------------------ model fallback

    def ask_model(self, conv: dict, ship: dict, st: dict, p: Parsed) -> None:
        # While we are collecting an address, free text may be one. It stays on our server.
        if st.get("ask") in ("address", "line1", "landmark", "pincode") or st["draft"].get("address") is not None or len(norm(p.text)) < 3:
            return
        known = [ship["phone"], ship["line1"], ship["landmark"], ship["pincode"], *ship["name"].split(),
                 *re.split(r"[,\s]+", ship["line1"])]
        today = clock.now().date()
        label = llm.classify(mask(p.text, known), ship["reason"], f"{today:%A %d %B %Y}")
        if not label:
            return
        self.s.add_llm_use(conv, label.tokens_in, label.tokens_out)
        self.s.event(ship, "model_labelled", conv["id"], intent=label.intent)
        flags = {"cancel_order": "cancel", "pay_online": "prepaid", "pay_cash": "cash", "address_problem": "address_bad",
                 "address_is_correct": "address_ok", "stop_messages": "stop", "abusive": "abuse", "asks_discount_or_refund": "promise",
                 "wants_human": "human", "will_reply_later": "later", "already_received": "received", "already_paid": "paid",
                 "product_problem": "product", "wants_delivery": "want", "off_topic": "off_topic"}
        if label.intent in flags:
            setattr(p, flags[label.intent], True)
        p.info = {"asks_about_order": "order", "asks_when": "when", "asks_who_you_are": "who"}.get(label.intent)
        if label.intent in ("reschedule", "wants_delivery", "pay_online", "pay_cash"):
            p.when = When(day=today + timedelta(days=label.days) if label.days is not None else None, slot=label.slot)
        if label.language and not p.lang and label.language in brand_config(ship["brand"])["languages"]:
            self.s.set_conv(conv, lang=label.language)

    # ------------------------------------------------------------ voice: the same agent, spoken

    def set_call(self, conv: dict, status: str) -> None:
        conv["state"]["call"] = {"status": status, "at": clock.ts()}
        self.s.set_conv(conv, state=conv["state"])
        self.s.event(self.s.shipment(conv["shipment_id"]), f"voice_call_{status}", conv["id"])

    def call_action(self, cid: str, action: str) -> str | None:
        """answer, decline or end. Returns what to say first when the call is answered."""
        with self.s.lock("conv:" + cid):
            conv = self.s.conv(cid)
            status = (conv["state"].get("call") or {}).get("status")
            if action == "answer" and status == "ringing" and not self.s.is_opted_out(self.s.shipment(conv["shipment_id"])):
                self.set_call(conv, "answered")
                return self.opener(self.s.shipment(conv["shipment_id"]), conv["lang"])
            if action == "decline" and status == "ringing":
                self.set_call(conv, "declined")
            elif action == "end" and status == "answered":
                self.set_call(conv, "ended")
            else:
                return None
        self.give_up(cid)  # a call that settled nothing goes to the desk
        return None

    def end_stale_calls(self) -> None:
        for row in self.s.db.all("SELECT id FROM conversations WHERE status = 'active' AND state LIKE ?", ('%"call": {"status": "%',)):
            with self.s.lock("conv:" + row["id"]):
                conv = self.s.conv(row["id"])
                call = conv["state"].get("call") or {}
                quiet_since = max(call.get("at", 0), conv["last_in_at"] or 0)
                if call.get("status") == "ringing" and clock.ts() - call["at"] > settings.call_rings_s:
                    self.set_call(conv, "missed")
                elif call.get("status") == "answered" and clock.ts() - quiet_since > 600:
                    self.set_call(conv, "ended")
                else:
                    continue
            self.give_up(row["id"])

    # ------------------------------------------------------------ silence

    def remind(self, cid: str) -> bool:
        with self.s.lock("conv:" + cid):
            conv = self.s.conv(cid)
            ship = self.s.shipment(conv["shipment_id"])
            if conv["status"] != "active" or conv["mode"] != "agent" or conv["reminded_at"] or self.s.is_opted_out(ship):
                return False
            self.s.set_conv(conv, reminded_at=clock.ts())  # set first: a crash may skip it, never double it
            self.s.event(ship, "reminder_sent", cid)
            text = t("reminder", conv["lang"], brand=ship["brand"]) + "\n\n" + self.question(conv, ship, {"draft": {}, **conv["state"]})
            self.s.add_message(conv, ship, "agent", text.strip())
            return True

    def can_call(self, conv: dict, ship: dict) -> bool:
        return (settings.voice_enabled and brand_config(ship["brand"])["voice"] and not conv["first_reply_at"]
                and not conv["state"].get("call") and not self.s.is_opted_out(ship))

    def give_up(self, cid: str) -> None:
        """The reminder went unanswered: ring once if we may, otherwise hand over to the desk."""
        with self.s.lock("conv:" + cid):
            conv = self.s.conv(cid)
            call = conv["state"].get("call") or {}
            if call.get("status") in ("ringing", "answered"):
                return
            if (conv["status"] == "active" and conv["mode"] == "agent" and conv["reminded_at"]
                    and self.can_call(conv, self.s.shipment(conv["shipment_id"]))):
                self.set_call(conv, "ringing")
                return
            if conv["status"] == "active" and conv["mode"] == "agent" and conv["reminded_at"]:
                never = not conv["first_reply_at"]
                reason = "no reply after one reminder" if never else "stopped replying"
                self.s.set_conv(conv, status="handoff", handoff_reason=reason, outcome="no_reply" if never else conv["outcome"])
                self.s.event(self.s.shipment(conv["shipment_id"]), "handed_to_desk", cid, reason=reason)
