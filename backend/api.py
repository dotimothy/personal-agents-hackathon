import asyncio
import json
import logging
from contextlib import asynccontextmanager, contextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend import card_chat, card_quotes, engine, rewards, store
from backend.models.contracts import CardEdit, CardInput, Dashboard, MessageInput, Mission, PurchaseInput, Revision

log = logging.getLogger(__name__)


async def worker(stop, adapter):
    while not stop.is_set():
        try:
            await asyncio.to_thread(engine.tick, adapter)
        except Exception:
            log.error("Local mission worker could not access the demo store.")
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


@app.get("/ready")
def ready():
    with store.database() as db:
        if not store.current(db):
            raise HTTPException(503, "Demo database is not ready.")
    return {"status": "ready", "simulation": True}


@app.get("/dashboard", response_model=Dashboard)
def dashboard():
    with store.database() as db:
        return store.dashboard(db)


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


def scan(db):
    row = store.current(db)
    # Only a read-only rescan is possible here. A prior write must be verified first.
    if row["status"] == "paused":
        if row["attempt_count"] > 0:
            store.transition(db, "verifying", "mission.verifying")
        else:
            db.execute("UPDATE mission SET approval_id=NULL,terms=NULL WHERE id=?", (store.MISSION,))
            store.transition(db, "discovered", "mission.retried")
    return store.mission(db)


@app.post("/agent/scan", response_model=Mission, dependencies=[Depends(mutation)])
def scan_view():
    with store.database(write=True) as db:
        return scan(db)


@app.get("/transactions")
def transactions():
    with store.database() as db:
        rows = db.execute("SELECT * FROM transactions WHERE user_id=? ORDER BY posted_on DESC", (store.USER,))
        return [dict(row, simulation=True) for row in rows]


@app.get("/messages")
def messages():
    with store.database() as db:
        return [dict(r) for r in db.execute("SELECT * FROM messages ORDER BY id")]


@app.post("/messages", dependencies=[Depends(mutation)])
def send_message(input: MessageInput):
    content = input.content.strip()
    if not content:
        raise HTTPException(422, "Enter a message.")
    words = content.lower()
    with store.database(write=True) as db:
        store.message(db, "user", content)
        card_response = card_chat.reply(db, store.USER, content)
        if card_response is not None:
            reply = card_response
        elif any(word in words for word in ("saved", "saving", "recovered")):
            total = store.dashboard(db)["estimated_annual_savings_cents"]
            reply = f"Verified demo cancellations project ${total/100:.2f} in annual savings. Recovered cash is $0.00."
        elif any(word in words for word in ("gym", "fitness", "membership", "rescan")):
            item = scan(db)
            reply = f"Demo Fitness • {item['current_action']}."
            if item["status"] == "awaiting_approval":
                terms = item["terms"]
                reply += (f" Cancellation takes effect {terms['effective_date']} with a ${terms['fee_cents']/100:.2f} fee."
                          " Use the approval controls on the mission to confirm or decline.")
            elif item["error"]:
                reply += " " + item["error"]
        else:
            reply = "I can check the gym membership, summarize savings, or compare your demo cards for a planned purchase."
        reply_id = store.message(db, "assistant", reply)
        store.event(db, "message.created", {"message_id": reply_id})
        return {"id": reply_id, "role": "assistant", "content": reply}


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
