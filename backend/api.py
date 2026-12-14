import asyncio
import json
import logging
import os
from pathlib import Path
from contextlib import asynccontextmanager, contextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend import board_log, auto_mode, browser_activity, card_quotes, conversation, discovery, engine, free_trials, moving, rewards, savings_activity, store, transaction_activity, vendors
from backend import concert, workflow_followup
from backend.integrations import local_mail, scan_tracing
from backend.models.contracts import BrowserSession, RequestDetail, AutoPermissions, MailApproval, CardEdit, CardInput, Dashboard, MessageInput, Mission, PurchaseInput, Revision, Transaction

log = logging.getLogger(__name__)


def process_local_mail():
    with store.database(write=True) as db:
        local_mail.process_pending(db, store.USER)
        workflow_followup.notify_if_idle(db)


async def worker(stop, adapter):
    run_scan = scan_tracing.instrument(auto_mode.finish_scan)
    while not stop.is_set():
        try:
            await asyncio.to_thread(auto_mode.tick, run_scan)
        except Exception:
            log.exception("Automatic scan could not finish.")
        try:
            await asyncio.to_thread(engine.tick, adapter)
            await asyncio.to_thread(moving.tick)
            await asyncio.to_thread(concert.tick)
            await asyncio.to_thread(free_trials.tick)
        except Exception:
            log.error("Local mission worker could not access the demo store.")
        try:
            await asyncio.to_thread(process_local_mail)
        except Exception:
            log.error("Local mailbox worker could not process pending mail.")
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.4)
        except TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app):
    from backend import gym_browser
    store.initialize()
    stop = asyncio.Event()
    task = asyncio.create_task(worker(stop, gym_browser))
    try:
        yield
    finally:
        stop.set()
        await task


app = FastAPI(title="Recoup Offline Demo", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


def mutation(request: Request):
    # Same-origin dashboard sends a custom header. No CORS preflight is granted.
    if request.headers.get("X-Recoup-Client") != "dashboard":
        raise HTTPException(403, "Use the local demo dashboard.")


def known(mission_id: str):
    if mission_id != store.MISSION:
        raise HTTPException(404, "Mission not found.")


@app.get("/health")
def health():
    return {"status": "ok", "simulation": True}


@app.get("/integrations/health")
def integration_health():
    with store.database() as db:
        mailbox = local_mail.state(db, store.USER)
    email = {"provider": mailbox["provider"], "simulation": True, "status": "ready"}
    if os.environ.get("RECOUP_PHOTON_ENABLED") != "1":
        return {"messaging": "web_chat", "photon": {"enabled": False}, "email": email}
    with store.database() as db:
        table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='photon_replies'").fetchone()
        counts = dict(db.execute("SELECT state, COUNT(*) FROM photon_replies GROUP BY state")) if table else {}
    return {"messaging": "photon", "photon": {"enabled": True, "outbound": counts}, "email": email}


@app.get("/ready")
def ready():
    with store.database() as db:
        if not store.current(db):
            raise HTTPException(503, "Demo database is not ready.")
    return {"status": "ready", "simulation": True}


@app.get("/dashboard", response_model=Dashboard)
def dashboard():
    with store.database() as db:
        last = db.execute("""SELECT json_extract(payload, '$.provider') FROM events
                             WHERE user_id=? AND type='message.created'
                             AND json_extract(payload, '$.provider') IS NOT NULL
                             AND json_extract(payload, '$.message_id') > ?
                             ORDER BY event_id DESC LIMIT 1""", (store.USER, store.local_chat_cutoff(db))).fetchone()
        move_plan, savings_run = moving.latest(db), savings_activity.latest(db)
        return dict(
            store.dashboard(db), board_requests=board_log.feed(db), move_plan=move_plan, cancellation_frames=browser_activity.frames(db),
            concert_state=concert.board_state(db), browser_session=browser_activity.latest_session(db), free_trials=free_trials.snapshot(db),
            demo_session=store.current(db)["created_at"] if os.getenv("RECOUP_DEMO_RESTART_FILE") else None,
            demo_auto_approve=store.demo_auto_approve(db), demo_invitation=savings_activity.pending_invitation(db),
            savings_run=savings_run, last_chat_provider=last[0] if last else None, auto_scan=auto_mode.overview(db),
            photon_enabled=os.environ.get("RECOUP_PHOTON_ENABLED") == "1",
            transaction_activity=transaction_activity.snapshot(db, savings_run, move_plan),
        )


@app.post("/demo/restart", status_code=202, dependencies=[Depends(mutation)])
def restart_demo():
    destination = os.getenv("RECOUP_DEMO_RESTART_FILE")
    if os.getenv("RECOUP_DEMO_WAIT") != "1" or not destination:
        raise HTTPException(409, "Demo restart is available in a fresh demo session.")
    try:
        Path(destination).touch(exist_ok=True)
    except OSError:
        raise HTTPException(503, "The demo launcher could not be reached.") from None
    return Response(status_code=202)


@app.get("/board/requests/{request_id}", response_model=RequestDetail)
def board_request(request_id: int):
    with store.database() as db:
        detail = board_log.detail(db, request_id)
        if detail is None:
            raise HTTPException(404, "Board request not found")
        return detail


@app.get("/missions", response_model=list[Mission])
def missions():
    return dashboard()["missions"]


@app.get("/missions/{mission_id}", response_model=Mission)
def mission_view(mission_id: str):
    with store.database() as db:
        if mission_id == card_quotes.MISSION:
            return card_quotes.mission(require_card_event(db), store.USER)
        known(mission_id)
        return store.mission(db)


def require_card_event(db):
    row = card_quotes.latest_event(db, store.USER)
    if row is None:
        raise HTTPException(404, "No recommendation delivered yet.")
    return row


@app.get("/missions/{mission_id}/evidence")
def evidence_view(mission_id: str):
    with store.database() as db:
        if mission_id == card_quotes.MISSION:
            return [card_quotes.evidence(require_card_event(db))]
        known(mission_id)
        return [dict(r, simulation=True) for r in db.execute("SELECT * FROM evidence WHERE mission_id=? ORDER BY id", (store.MISSION,))]


@app.get("/missions/{mission_id}/traces", dependencies=[Depends(known)])
def trace_view():
    with store.database() as db:
        return [dict(r, simulation=True) for r in db.execute(
            "SELECT * FROM traces WHERE mission_id=? ORDER BY id", (store.MISSION,)
        )]


def decision(input: Revision, approve):
    with store.database(write=True) as db:
        try:
            return engine.decide(db, input.revision, approve)
        except engine.Conflict as exc:
            raise HTTPException(409, str(exc)) from exc


@app.post("/missions/{mission_id}/approve", response_model=Mission, dependencies=[Depends(known), Depends(mutation)])
def approve(input: Revision):
    return decision(input, True)


@app.post("/missions/{mission_id}/reject", response_model=Mission, dependencies=[Depends(known), Depends(mutation)])
def reject(input: Revision):
    return decision(input, False)


@app.post("/agent/scan", response_model=Mission, dependencies=[Depends(mutation)])
def scan_view():
    with store.database(write=True) as db:
        return conversation.scan(db)


@app.get("/browser/frames/{frame_id}")
def browser_frame(frame_id: int):
    with store.database() as db:
        frame = db.execute("SELECT image FROM cancellation_frames WHERE id=?", (frame_id,)).fetchone()
    if frame is None:
        raise HTTPException(404, "Browser frame unavailable.")
    return Response(frame[0], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/browser/live", response_model=BrowserSession | None)
def browser_live():
    with store.database() as db:
        return browser_activity.latest_session(db)


@app.get("/browser/video/{frame_id}")
def video_frame(frame_id: int):
    with store.database() as db:
        row = db.execute("SELECT image FROM browser_video WHERE id=?", (frame_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Browser recording expired.")
    return Response(row[0], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/transactions", response_model=list[Transaction])
def transactions():
    with store.database() as db:
        rows = discovery.transactions(db, store.USER)
        return [dict(row, simulation=True, example_vendor=vendors.example(row["merchant"])) for row in rows]


@app.get("/auto-mode")
def auto_mode_view():
    with store.database() as db:
        return auto_mode.state(db)


@app.put("/auto-mode", dependencies=[Depends(mutation)])
def set_auto_permissions(permissions: AutoPermissions):
    with store.database(write=True) as db:
        try:
            return auto_mode.configure(db, permissions.model_dump(exclude_none=True))
        except engine.Conflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc


@app.get("/mail")
def mailbox_view():
    with store.database() as db:
        return local_mail.state(db, store.USER)


@app.post("/mail/refund-request", dependencies=[Depends(mutation)])
def request_price_adjustment(approval: MailApproval):
    with store.database(write=True) as db:
        try:
            return local_mail.send_request(db, store.USER, approval.revision)
        except local_mail.Conflict as exc:
            raise HTTPException(409, str(exc)) from exc


@app.get("/messages")
def messages():
    with store.database() as db:
        return [dict(r) for r in db.execute(
            "SELECT * FROM messages WHERE id > ? ORDER BY id", (store.local_chat_cutoff(db),)
        )]


@app.delete("/messages", status_code=204, dependencies=[Depends(mutation)])
def clear_messages():
    if os.getenv("RECOUP_PHOTON_ENABLED") == "1":
        raise HTTPException(409, "Clear Chat is available in the local chat fallback.")
    with store.database(write=True) as db:
        store.clear_local_chat(db)


@app.post("/messages", dependencies=[Depends(mutation)])
def send_message(input: MessageInput):
    content = input.content.strip()
    if not content:
        raise HTTPException(422, "Enter a message.")
    route = conversation.route_message(content)
    with store.database(write=True) as db:
        return conversation.respond(db, content, route=route)


def read_events(cursor):
    with store.database() as db:
        rows = db.execute("SELECT * FROM events WHERE event_id>? ORDER BY event_id LIMIT 100", (cursor,))
        return [dict(row, payload=json.loads(row["payload"]), simulation=True) for row in rows]


@app.get("/events")
async def events(request: Request, last_event_id: int = Header(default=0, ge=0, le=9223372036854775807)):
    async def stream():
        cursor = last_event_id
        idle = 0
        while not await request.is_disconnected():
            batch = await asyncio.to_thread(read_events, cursor)
            for entry in batch:
                cursor = entry["event_id"]
                yield f"id: {cursor}\ndata: {json.dumps(entry)}\n\n"
            if not batch:
                if idle % 20 == 0:
                    yield ": heartbeat\n\n"
                idle += 1
                await asyncio.sleep(0.5)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@contextmanager
def wallet_write():
    try:
        with store.database(write=True) as db:
            yield db
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/cards")
def list_cards():
    with store.database() as db:
        return rewards.cards(db, store.USER)


@app.get("/cards/products")
def list_products():
    return rewards.products()


@app.post("/cards", dependencies=[Depends(mutation)], status_code=201)
def new_card(input: CardInput):
    with wallet_write() as db:
        return rewards.add_card(db, store.USER, input.model_dump())


@app.patch("/cards/{card_id}", dependencies=[Depends(mutation)])
def edit_card(card_id: str, input: CardEdit):
    with wallet_write() as db:
        return rewards.update_card(db, store.USER, card_id, input.model_dump(exclude_unset=True))


@app.delete("/cards/{card_id}", dependencies=[Depends(mutation)])
def remove_card(card_id: str):
    with wallet_write() as db:
        rewards.delete_card(db, store.USER, card_id)
        return {"id": card_id}


@app.post("/rewards/recommend", dependencies=[Depends(mutation)])
def recommend_card(input: PurchaseInput):
    with wallet_write() as db:
        return card_quotes.recommend(db, store.USER, input.model_dump(exclude_none=True))


@app.get("/rewards/history")
def quote_history():
    with store.database() as db:
        return rewards.history(db, store.USER)
