"""Receive and reply to messages in one operator-linked Photon direct space."""

import asyncio
import hashlib
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request

from backend import board_log, conversation, store
from backend.integrations import photon_config, photon_history, photon_protocol

log = logging.getLogger(__name__)


def identity(config):
    fields = [config.project_id, config.space_id, config.peer_id, config.agent_id]
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def initialize(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS photon_replies (
            binding TEXT NOT NULL, event_id TEXT NOT NULL, message_id TEXT NOT NULL,
            reply_id INTEGER REFERENCES messages(id), state TEXT NOT NULL DEFAULT 'pending',
            provider_id TEXT, attempts INTEGER NOT NULL DEFAULT 0, first_attempt INTEGER,
            next_attempt INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(binding,message_id), UNIQUE(binding,event_id)
        )
    """)
    db.execute("""CREATE TABLE IF NOT EXISTS photon_incoming (
        binding TEXT NOT NULL, message_id TEXT NOT NULL, content TEXT NOT NULL,
        leased_until INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(binding,message_id),
        FOREIGN KEY(binding,message_id) REFERENCES photon_replies(binding,message_id)
    )""")


def receive(config, event):
    binding = identity(config)
    with store.database(write=True) as db:
        inserted = db.execute("""
            INSERT INTO photon_replies(binding,event_id,message_id) VALUES(?,?,?)
            ON CONFLICT DO NOTHING
        """, (binding, event["event_id"], event["message_id"])).rowcount
        if not inserted:
            return
        board_log.received(db, event.get("platform", "photon"), event["content"], binding, event["message_id"])
        db.execute("INSERT INTO photon_incoming(binding,message_id,content) VALUES(?,?,?)",
                   (binding, event["message_id"], event["content"]))


def prepare_one(binding):
    with store.database(write=True) as db:
        row = db.execute("""SELECT * FROM photon_incoming WHERE binding=? ORDER BY rowid LIMIT 1""",
                         (binding,)).fetchone()
        if not row or row["leased_until"] > time.time():
            return
        lease = int(time.time()) + 45
        args = (binding, row["message_id"])
        db.execute("UPDATE photon_incoming SET leased_until=? WHERE binding=? AND message_id=?", (lease, *args))
        req = db.execute("SELECT id FROM board_requests WHERE binding=? AND remote_id=?", args).fetchone()
        if req:
            db.execute("UPDATE board_requests SET state='routing' WHERE id=?", (req[0],))
            store.event(db, "board.routing", {"request": req[0]})
    route = conversation.route_message(row["content"], channel="photon", binding=binding)
    with store.database(write=True) as db:
        claimed = db.execute("DELETE FROM photon_incoming WHERE binding=? AND message_id=? AND leased_until=?",
                             (*args, lease)).rowcount
        if claimed:
            reply = conversation.respond(db, row["content"], channel="photon", photon_identity=binding, route=route, request_id=req[0] if req else None)
            db.execute("UPDATE photon_replies SET reply_id=? WHERE binding=? AND message_id=?",
                       (reply["id"], *args))


def deliver_one(config, send=None, now=None):
    """Lease an outbound reply before sending; retry with the original provider key."""
    timestamp = int(time.time()) if now is None else now
    binding = identity(config)
    prepare_one(binding)
    with store.database(write=True) as db:
        # Photon's deduplication guarantee lasts at least 24 hours. Leave a margin.
        expired = db.execute("""UPDATE photon_replies SET state='paused' WHERE binding=?
                      AND state IN ('pending','sending') AND first_attempt<=?""",
                   (binding, timestamp - 23 * 3600)).rowcount
        if expired:
            store.event(db, "notification.updated", {"state": "paused"})
        row = db.execute("""
            SELECT p.*,m.content FROM photon_replies p JOIN messages m ON m.id=p.reply_id
            WHERE p.binding=? AND p.state IN ('pending','sending')
            ORDER BY m.id LIMIT 1
        """, (binding,)).fetchone()
        if not row or row["next_attempt"] > timestamp:
            return False
        args = (binding, row["message_id"])
        db.execute("""UPDATE photon_replies SET state='sending', attempts=attempts+1,
                      next_attempt=?,first_attempt=COALESCE(first_attempt,?)
                      WHERE binding=? AND message_id=?""", (timestamp + 60, timestamp, *args))
        if row["message_id"].startswith("demo-start:"):
            store.event(db, "notification.updated", {"message_id": row["reply_id"], "state": "sending"})
    key = hashlib.sha256((binding + ":" + row["message_id"]).encode()).hexdigest()
    sender = send or photon_protocol.send_reply
    provider_id = None
    retry_at = 0
    try:
        provider_id = sender(config, row["content"], key)
        state = "accepted"
    except photon_protocol.SendError as exc:
        state = "pending" if exc.retryable else "paused"
        delay = min(300, 2 ** min(row["attempts"] + 1, 9))
        retry_at = timestamp + max(delay, getattr(exc, "retry_after", 0) or 0)
    with store.database(write=True) as db:
        changed = db.execute("""UPDATE photon_replies SET state=?,provider_id=?,next_attempt=?
                      WHERE binding=? AND message_id=? AND attempts=?""",
                   (state, provider_id, retry_at, *args, row["attempts"] + 1)).rowcount
        if changed:
            store.event(db, "notification.updated", {"message_id": row["reply_id"], "state": state})
    return True


async def dispatch(config, stop):
    while not stop.is_set():
        try:
            worked = await asyncio.to_thread(deliver_one, config)
        except Exception:
            log.error("Photon reply processing was interrupted.")
            worked = False
        if not worked:
            try:
                await asyncio.wait_for(stop.wait(), timeout=0.5)
            except TimeoutError:
                pass


@asynccontextmanager
async def lifespan(app):
    config = photon_config.load_config()
    if not config:
        raise RuntimeError("Photon is disabled or its configuration is incomplete. See PHOTON.md.")
    store.initialize()
    with store.database(write=True) as db:
        initialize(db)
        app.state.demo_started_at = (
            datetime.fromisoformat(store.current(db)["created_at"])
            if os.getenv("RECOUP_DEMO_WAIT") == "1"
            else None
        )
    app.state.config = config
    stop = asyncio.Event()
    task = asyncio.create_task(dispatch(config, stop))
    tasks = [task]
    if app.state.demo_started_at and os.environ.get("RECOUP_PHOTON_SYNC_HISTORY") == "1":
        tasks.append(asyncio.create_task(photon_history.follow(config, stop, app.state.demo_started_at, receive)))
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(*tasks)


# Only this small application is intended as the target of a public HTTPS webhook.
app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def runtime_id(config):
    return hashlib.sha256(f"{identity(config)}:{store.path()}".encode()).hexdigest()


@app.get("/health")
def health(request: Request):
    return {"status": "ready", "runtime": runtime_id(request.app.state.config),
            "providers": os.getenv("RECOUP_PROVIDERS") == "1"}


@app.post("/webhooks/photon")
async def webhook(request: Request):
    config = request.app.state.config
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 256 * 1024:
            raise HTTPException(413, "Event too large.")
        body.extend(chunk)
    try:
        event = photon_protocol.parse_event(
            bytes(body), request.headers, config, not_before=request.app.state.demo_started_at, include_platform=True
        )
    except PermissionError:
        raise HTTPException(403, "Event could not be authenticated.") from None
    except ValueError:
        raise HTTPException(400, "Malformed event.") from None
    if event is not None:
        await asyncio.to_thread(receive, config, event)
    return {"received": True}
