"""HTTP layer: test hooks, customer chat, ops console and the TMS webhook."""
import hashlib
import hmac
import logging
import re
import secrets
import statistics
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import anyio.to_thread
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import clock, demo, llm, practice, proof
from .agent import RESCUES, Agent
from .brands import all_brands
from .config import settings
from .db import DB
from .links import find_links
from .masking import mask_phone, setup_logging
from .nlu import VALID_PIN
from .patterns import find_patterns
from .priority import bookings_by_pincode, score
from .service import Service
from .tms import TMSError, TMSRejected
from .worker import Worker

log = logging.getLogger("web")
STATIC = Path(__file__).parent / "static"
RESCUED = ("reattempt", "address_update", "prepaid")


class EvalStart(BaseModel):
    awb: str
    tms_api_key: str


class Text(BaseModel):
    text: str = Field(max_length=2000)


class Action(BaseModel):
    action: str
    payload: dict = {}


class Login(BaseModel):
    password: str


class PracticeStart(BaseModel):
    reason: Literal[tuple(practice.REASONS)]
    lang: Literal[practice.LANGS]
    name: str = Field("Asha", max_length=30)


class PracticeFault(BaseModel):
    fault: Literal[practice.FAULTS]
    status: int = Field(422, ge=400, le=599)
    message: str = Field("", max_length=200)


def chat_detail(service: Service, agent: Agent, cid: str) -> dict:
    """One chat with its shipment, timeline, writes and priority."""
    conv = service.conv(cid)
    if not conv:
        raise HTTPException(404, "No such conversation")
    ship = service.shipment(conv["shipment_id"])
    ship["phone"] = mask_phone(ship["phone"])
    ship.pop("phone_hash")
    state = conv.pop("state")
    call = (state.get("call") or {}).get("status")
    if conv["status"] == "handoff":
        wish = state.get("wish") or {}
        last = [m["text"] for m in service.messages(cid) if m["sender"] == "customer"][-1:]
        conv["brief"] = {"why": conv["handoff_reason"], "last": last[0] if last else None, "day": wish.get("day"), "slot": wish.get("slot"),
                         "address": wish.get("address"), "note": state.get("note"), "alt_phone": mask_phone(state.get("alt_phone")) if state.get("alt_phone") else None,
                         "saved": [r["action"] for r in service.db.all("SELECT action FROM writes WHERE shipment_id = ? AND status = 'done' ORDER BY id", (ship["id"],))],
                         "next": agent.next_step(conv["handoff_reason"] or "")}
    conv["call"] = call
    conv["next_step"] = ("reminder" if not conv["reminded_at"] else "call" if not call and settings.voice_enabled
                         and all_brands().get(ship["brand"], all_brands()["default"])["voice"] and not conv["first_reply_at"] else "desk")
    events = service.db.all("SELECT id, kind, detail, created_at FROM events WHERE shipment_id = ? ORDER BY id", (ship["id"],))
    return {"conversation": conv, "shipment": ship, "messages": service.messages(cid), "events": events, "writes": proof.writes(service.db, ship),
            "priority": score(ship, bookings_by_pincode(service.db, ship["tenant_id"]).get(ship["pincode"], 0))}


def create_app(service: Service | None = None, background: bool = True) -> FastAPI:
    setup_logging()
    service = service or Service(DB(settings.database_url))
    agent = Agent(service)
    worker = Worker(agent)
    secret = (settings.session_secret or secrets.token_hex(16)).encode()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # A turn can wait on the TMS rate limit, so allow many to wait at the same time.
        anyio.to_thread.current_default_thread_limiter().total_tokens = 100
        if background:
            worker.run_in_background()
        yield
        worker.stop.set()

    app = FastAPI(title="Dellivery NDR rescue", lifespan=lifespan, docs_url="/api/docs", redoc_url=None)
    app.state.service, app.state.agent, app.state.worker = service, agent, worker

    # ---------------------------------------------------------------- pages

    @app.get("/healthz")
    def health():
        service.db.one("SELECT 1 AS ok")
        return {"ok": True, "eval_hooks": settings.eval_hooks, "model": settings.llm_provider if llm.enabled() else "none",
                "model_last_call": llm.last_result, "poll": worker.status, "tms": service.health.report()}

    @app.get("/")
    def console_page():
        return FileResponse(STATIC / "console.html", headers={"Cache-Control": "no-cache"})

    @app.get("/chat/{token}")
    def chat_page(token: str):
        return FileResponse(STATIC / "chat.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    # ---------------------------------------------------------------- test hooks

    def hooks_on():
        if not settings.eval_hooks:
            raise HTTPException(404, "Test hooks are off. Set EVAL_HOOKS_ENABLED=true.")

    def as_messages(texts: list[str]) -> list[dict]:
        return [{"text": x} for x in texts]

    @app.post("/api/eval/conversations", dependencies=[Depends(hooks_on)])
    def eval_start(body: EvalStart):
        tenant = service.tenant(body.tms_api_key, "eval")
        try:
            ndr = service.client(tenant["id"]).find_ndr(body.awb)
        except TMSRejected as exc:
            raise HTTPException(401 if exc.status in (401, 403) else 404 if exc.status == 404 else 502, exc.message)
        except TMSError as exc:
            raise HTTPException(503, f"The TMS did not answer in time: {exc}")
        if not ndr:
            raise HTTPException(404, "No NDR for this AWB")
        conv, texts = agent.start(service.save_ndr(tenant["id"], ndr), "eval")
        return {"conversation_id": conv["id"], "messages": as_messages(texts)}

    @app.post("/api/eval/conversations/{cid}/messages", dependencies=[Depends(hooks_on)])
    def eval_message(cid: str, body: Text):
        if not service.conv(cid):
            raise HTTPException(404, "No such conversation")
        return {"messages": as_messages(agent.receive(cid, body.text))}

    # ---------------------------------------------------------------- customer chat

    def by_token(token: str) -> dict:
        row = service.db.one("SELECT id FROM conversations WHERE token = ?", (token,))
        if not row:
            raise HTTPException(404, "This chat link is not valid")
        return service.conv(row["id"])

    @app.get("/api/chat/{token}")
    def chat_read(token: str):
        conv = by_token(token)
        ship = service.shipment(conv["shipment_id"])
        call = (conv["state"].get("call") or {}).get("status")
        return {"call": call if call in ("ringing", "answered") else None, "brand": ship["brand"], "awb": ship["awb"], "lang": conv["lang"], "closed": service.is_opted_out(ship),
                "human": conv["mode"] == "human", "quick": agent.quick_replies(conv), "messages": service.messages(conv["id"])}

    @app.post("/api/chat/{token}")
    def chat_send(token: str, body: Text):
        conv = by_token(token)
        if body.text.strip():
            agent.receive(conv["id"], body.text.strip())
        return chat_read(token)

    @app.post("/api/chat/{token}/call")
    def chat_call(token: str, body: Action):
        if body.action not in ("answer", "decline", "end"):
            raise HTTPException(422, "Unknown action")
        return {"say": agent.call_action(by_token(token)["id"], body.action), **chat_read(token)}

    # ---------------------------------------------------------------- webhook

    @app.post("/webhooks/tms")
    async def webhook(request: Request, token: str = ""):
        if not settings.webhook_token or not hmac.compare_digest(token, settings.webhook_token):
            raise HTTPException(403, "Wrong token")
        # The body is only a hint. The NDR itself is always read back from the TMS.
        found = re.search(rb'"awb"\s*:\s*"([\w-]{4,40})"', (await request.body())[:20000])
        tenant = service.main_tenant()
        if found and tenant:
            def pull():
                ndr = service.client(tenant["id"]).find_ndr(found[1].decode(), background=True)
                if ndr:
                    service.save_ndr(tenant["id"], ndr)
                    worker.contact_new(tenant["id"])
            await anyio.to_thread.run_sync(pull)
        return {"ok": True}

    # ---------------------------------------------------------------- console

    def cookie_value() -> str:
        return hmac.new(secret, settings.console_password.encode(), hashlib.sha256).hexdigest()

    def signed_in(request: Request):
        if settings.console_password and not hmac.compare_digest(request.cookies.get("ndr_ops", ""), cookie_value()):
            raise HTTPException(401, "Sign in first")

    ops = [Depends(signed_in)]

    @app.post("/api/console/login")
    def login(body: Login, response: Response):
        if settings.console_password and not hmac.compare_digest(body.password.encode(), settings.console_password.encode()):
            raise HTTPException(401, "Wrong password")
        response.set_cookie("ndr_ops", cookie_value(), httponly=True, samesite="lax", max_age=7 * 86400,
                            secure=settings.public_url.startswith("https"))
        return {"ok": True}

    def source_filter(source: str) -> tuple[str, tuple]:
        return ("c.source = ?", (source,)) if source in ("live", "eval", "demo") else ("1 = 1", ())

    @app.get("/api/console/conversations", dependencies=ops)
    def conversations(status: str = "", reason: str = "", lang: str = "", brand: str = "", q: str = "", source: str = "", limit: int = 100):
        where, args = source_filter(source)
        clauses, params = [where], list(args)
        for col, value in (("c.status", status), ("s.reason", reason), ("c.lang", lang), ("s.brand", brand)):
            if value:
                clauses.append(f"{col} = ?")
                params.append(value)
        if q:
            clauses.append("(lower(s.awb) LIKE ? OR lower(s.name) LIKE ?)")
            params += [f"%{q.lower()}%"] * 2
        rows = service.db.all(
            "SELECT c.id, c.status, c.outcome, c.mode, c.lang, c.source, c.handoff_reason, c.started_at, c.updated_at, c.last_in_at, c.last_out_at, "
            "s.awb, s.brand, s.reason, s.name, s.attempt_no, s.attempted_at, s.cod_amount, s.pincode, s.tenant_id, "
            "(SELECT text FROM messages m WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1) AS last_text, "
            "(SELECT sender FROM messages m WHERE m.conversation_id = c.id ORDER BY m.id DESC LIMIT 1) AS last_sender "
            f"FROM conversations c JOIN shipments s ON s.id = c.shipment_id WHERE {' AND '.join(clauses)} "
            # Customers waiting for a person come first, longest wait on top. Then silent ones, then the rest.
            "ORDER BY CASE WHEN c.status = 'handoff' AND c.last_in_at IS NOT NULL AND c.mode = 'agent' THEN 0 WHEN c.status = 'handoff' THEN 1 ELSE 2 END, "
            "CASE WHEN c.status = 'handoff' THEN c.last_in_at END, c.updated_at DESC LIMIT ?", (*params, min(limit, 300)))
        near = {t: bookings_by_pincode(service.db, t) for t in {r["tenant_id"] for r in rows}}
        for r in rows:
            r["priority"] = score(r, near[r.pop("tenant_id")].get(r["pincode"], 0))["score"]
        # Someone waiting for an answer always comes first. The desk's other chats go by rescue priority.
        quiet = [i for i, r in enumerate(rows) if r["status"] == "handoff" and not (r["last_in_at"] and r["mode"] == "agent")]
        for i, r in zip(quiet, sorted((rows[i] for i in quiet), key=lambda r: -r["priority"])):
            rows[i] = r
        return {"conversations": rows}

    @app.get("/api/console/conversations/{cid}", dependencies=ops)
    def conversation(cid: str):
        return chat_detail(service, agent, cid)

    @app.get("/api/console/conversations/{cid}/links", dependencies=ops)
    def links(cid: str):
        _, ship = with_conv(cid)
        kind = service.db.one("SELECT kind FROM tenants WHERE id = ?", (ship["tenant_id"],))["kind"]
        return find_links(service.db, ship, same_phone_counts=kind != "eval")  # sandbox test NDRs all share one phone

    @app.get("/api/console/conversations/{cid}/tms", dependencies=ops)
    def tms_record(cid: str):
        conv = service.conv(cid) or {}
        if not conv:
            raise HTTPException(404, "No such conversation")
        ship = service.shipment(conv["shipment_id"])
        try:
            return proof.compare(service.db, service.client(ship["tenant_id"]), ship)
        except TMSError as exc:
            raise HTTPException(503, str(exc))

    def with_conv(cid: str):
        conv = service.conv(cid)
        if not conv:
            raise HTTPException(404, "No such conversation")
        return conv, service.shipment(conv["shipment_id"])

    @app.post("/api/console/conversations/{cid}/takeover", dependencies=ops)
    def takeover(cid: str):
        with service.lock("conv:" + cid):
            conv, ship = with_conv(cid)
            service.set_conv(conv, mode="human")
            service.event(ship, "human_took_over", cid)
        return {"ok": True}

    @app.post("/api/console/conversations/{cid}/handback", dependencies=ops)
    def handback(cid: str):
        with service.lock("conv:" + cid):
            conv, ship = with_conv(cid)
            st = conv["state"]
            # The draft is dropped, so a question about it can no longer be answered with a yes.
            ask = st.get("ask")
            ask = "address" if ask in ("line1", "landmark", "pincode") else ask
            st.update(draft={}, misses=0, ask=ask if ask in ("address", "choice", "cod") else "when")
            service.set_conv(conv, mode="agent", state=st, status="active" if conv["status"] == "handoff" else conv["status"], handoff_reason=None)
            service.event(ship, "handed_back_to_agent", cid)
        return {"ok": True}

    @app.post("/api/console/conversations/{cid}/send", dependencies=ops)
    def ops_send(cid: str, body: Text):
        with service.lock("conv:" + cid):
            conv, ship = with_conv(cid)
            if conv["status"] == "opted_out" or service.is_opted_out(ship):
                raise HTTPException(409, "This customer opted out. No more messages can be sent.")
            if conv["mode"] != "human":
                raise HTTPException(409, "Take over the chat first, so you and the agent do not both reply.")
            if not service.add_message(conv, ship, "ops", body.text.strip()):
                raise HTTPException(409, "This customer opted out. No more messages can be sent.")
        return {"ok": True}

    @app.post("/api/console/conversations/{cid}/action", dependencies=ops)
    def ops_action(cid: str, body: Action):
        """The desk books through the same ledger as the agent, so it cannot double book either."""
        if body.action not in (*RESCUES, "rto"):
            raise HTTPException(422, "Unknown action")
        with service.lock("conv:" + cid):
            conv, ship = with_conv(cid)
            p = {k: str(v).strip() for k, v in body.payload.items()}
            if body.action == "reattempt":
                if not re.fullmatch(r"\d{4}-\d\d-\d\d", p.get("date", "")) or p.get("slot") not in ("morning", "afternoon", "evening"):
                    raise HTTPException(422, "Pick a date and a slot")
                payload = {"date": p["date"], "slot": p["slot"], "note": "Booked by NDR desk"}
            elif body.action == "address":
                if not p.get("line1") or not VALID_PIN.fullmatch(p.get("pincode", "")):
                    raise HTTPException(422, "House number, street and a 6-digit pincode are needed")
                payload = {"line1": p["line1"], "landmark": p.get("landmark", ""), "city": p.get("city") or ship["city"], "pincode": p["pincode"]}
            else:
                payload = {"mode": "prepaid"} if body.action == "prepaid" else {"reason": p.get("reason") or "Confirmed by NDR desk"}
            service.event(ship, "desk_action", cid, action=body.action)
            result, detail = service.write(conv, ship, body.action, payload)
            if result == "conflict":
                raise HTTPException(409, "One is already saved for this shipment. Ask the TMS team to change it, so the courier does not get two.")
            if result == "rejected":
                raise HTTPException(422, f"The TMS said no: {detail}")
            if result == "done":
                outcome = {"reattempt": "reattempt", "address": "address_update", "prepaid": "prepaid", "rto": "rto"}[body.action]
                service.set_conv(conv, status="opted_out" if conv["status"] == "opted_out" else "resolved", outcome=outcome,
                                 resolved_at=conv["resolved_at"] or clock.ts(), handoff_reason=None)
        return {"result": result}

    @app.post("/api/console/conversations/{cid}/skip-wait", dependencies=ops)
    def skip_wait(cid: str):
        """For demos: act now as if the customer had stayed silent."""
        conv, ship = with_conv(cid)
        if not conv["reminded_at"]:
            return {"did": "reminder" if agent.remind(cid) else "nothing"}
        did = "call" if agent.can_call(conv, ship) else "handoff"
        if (conv["state"].get("call") or {}).get("status") == "ringing":
            agent.call_action(cid, "decline")
        else:
            agent.give_up(cid)
        return {"did": did}

    @app.post("/api/console/demo", dependencies=ops)
    def run_demo():
        """Plays scripted customers against real sandbox shipments. Marked 'demo' everywhere."""
        tenant = service.main_tenant()
        if not tenant:
            raise HTTPException(503, "Shipments are still loading from the TMS. Try again in a minute.")
        return {"started": demo.play(agent, tenant["id"])}

    @app.get("/api/console/metrics", dependencies=ops)
    def metrics(source: str = ""):
        where, args = source_filter(source)
        rows = service.db.all(
            "SELECT c.status, c.outcome, c.mode, c.lang, c.started_at, c.first_reply_at, c.resolved_at, c.llm_in, c.llm_out, c.handoff_reason, s.reason, "
            "(SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id AND m.sender IN ('agent', 'ops')) AS sent "
            f"FROM conversations c JOIN shipments s ON s.id = c.shipment_id WHERE {where}", args)
        contacted = [r for r in rows if r["sent"]]
        resolved = [r for r in contacted if r["resolved_at"]]
        rescued = [r for r in contacted if r["outcome"] in RESCUED]
        cost = sum(r["sent"] for r in contacted) * settings.whatsapp_inr_per_msg + sum(
            r["llm_in"] * settings.llm_usd_in + r["llm_out"] * settings.llm_usd_out for r in contacted) / 1e6 * settings.inr_per_usd
        minutes = [(r["resolved_at"] - r["started_at"]) / 60 for r in resolved]
        reasons = {}
        for r in contacted:
            row = reasons.setdefault(r["reason"], {"contacted": 0, "rescued": 0})
            row["contacted"] += 1
            row["rescued"] += r["outcome"] in RESCUED
        outcomes = {}
        for r in contacted:
            name = r["outcome"] or ("handoff" if r["status"] == "handoff" else "open")
            outcomes[name] = outcomes.get(name, 0) + 1
        loaded = service.db.one("SELECT COUNT(*) AS n FROM shipments s JOIN tenants t ON t.id = s.tenant_id WHERE t.kind = 'main'")["n"]
        waiting = service.db.one("SELECT COUNT(*) AS n FROM writes WHERE status = 'pending'")["n"]
        return {"shipments": loaded, "contacted": len(contacted), "replied": sum(bool(r["first_reply_at"]) for r in contacted),
                "resolved": len(resolved), "rescued": len(rescued), "rescued_pct": round(100 * len(rescued) / len(contacted), 1) if contacted else None,
                "median_minutes_to_resolve": round(statistics.median(minutes), 1) if minutes else None,
                "needs_human": sum(r["status"] == "handoff" for r in contacted), "opted_out": sum(r["status"] == "opted_out" for r in contacted),
                "cost_inr": round(cost, 2), "cost_per_rescue_inr": round(cost / len(rescued), 2) if rescued else None,
                "by_reason": reasons, "outcomes": outcomes, "pending_writes": waiting, "poll": worker.status}

    # ---------------------------------------------------------------- practice chats, each in its own room

    rooms = practice.Rooms()

    def room_view(room: practice.Room) -> dict:
        d = chat_detail(room.s, room.agent, room.cid)
        d["conversation"].pop("token")
        return {"id": room.id, **d, "quick": room.agent.quick_replies(room.s.conv(room.cid)), "closed": room.s.is_opted_out(room.s.shipment(d["shipment"]["id"])),
                "fault": room.tms.fault, "calls": room.tms.log, "matches": room.matches(), "turns_left": practice.MAX_TURNS - room.turns}

    def in_room(rid: str, act=None) -> dict:
        room = rooms.get(rid)
        if not room:
            raise HTTPException(404, "This practice chat has ended. Start a new one.")
        with room.lock:
            try:
                if act:
                    act(room)
            except practice.Full as exc:
                raise HTTPException(429, str(exc))
            return room_view(room)

    @app.post("/api/console/practice", dependencies=ops)
    def practice_start(body: PracticeStart):
        try:
            return room_view(rooms.open(body.reason, body.lang, body.name.strip() or "Asha"))
        except practice.Full as exc:
            raise HTTPException(429, str(exc))

    @app.get("/api/console/practice/{rid}", dependencies=ops)
    def practice_read(rid: str):
        return in_room(rid)

    @app.post("/api/console/practice/{rid}/say", dependencies=ops)
    def practice_say(rid: str, body: Text):
        return in_room(rid, lambda room: body.text.strip() and rooms.count_turn() or room.say(body.text.strip()))

    @app.post("/api/console/practice/{rid}/fault", dependencies=ops)
    def practice_fault(rid: str, body: PracticeFault):
        return in_room(rid, lambda room: room.tms.set_fault(body.fault, body.status, body.message.strip()))

    @app.post("/api/console/practice/{rid}/retry", dependencies=ops)
    def practice_retry(rid: str):
        return in_room(rid, lambda room: room.retry())

    @app.get("/api/console/patterns", dependencies=ops)
    def patterns():
        tenant = service.main_tenant()
        return find_patterns(service.db, tenant["id"]) if tenant else {"groups": [], "pincodes": []}

    @app.get("/api/console/brands", dependencies=ops)
    def brands():
        return all_brands()

    @app.exception_handler(Exception)
    async def crash(_: Request, exc: Exception):
        log.exception("unhandled %s", type(exc).__name__)
        return JSONResponse({"detail": "Something went wrong on our side"}, status_code=500)

    return app
