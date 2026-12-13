"""Request-scoped evidence shown on the local Saving Board."""
import json

from backend import store


def initialize(db):
    existing = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='board_requests'").fetchone()
    db.execute("""CREATE TABLE IF NOT EXISTS board_requests (
        id INTEGER PRIMARY KEY, platform TEXT NOT NULL, content TEXT NOT NULL, received_at TEXT NOT NULL,
        state TEXT NOT NULL, binding TEXT, remote_id TEXT, reply_id INTEGER REFERENCES messages(id),
        workflow TEXT, workflow_id INTEGER, includes_gym INTEGER NOT NULL DEFAULT 0, UNIQUE(binding,remote_id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS board_operations (
        id INTEGER PRIMARY KEY, workflow TEXT NOT NULL, workflow_id INTEGER NOT NULL, sponsor TEXT NOT NULL,
        title TEXT NOT NULL, detail TEXT NOT NULL, provider TEXT NOT NULL, stamp TEXT NOT NULL,
        duration_ms INTEGER, traced INTEGER NOT NULL, ledger TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS board_operation_scope ON board_operations(workflow,workflow_id,id)")
    if existing:
        return
    # Older gateways recorded the channel and the processed message, but not its transport or arrival time.
    inbox = db.execute("""SELECT e.event_id, e.timestamp, json_extract(e.payload,'$.channel') AS channel,
        m.content FROM events e JOIN messages m ON m.id=json_extract(e.payload,'$.message_id')
        WHERE e.type='message.created' AND m.role='user' ORDER BY e.event_id""").fetchall()
    for row in inbox:
        reply = db.execute("""SELECT e.event_id,m.id FROM events e JOIN messages m
            ON m.id=json_extract(e.payload,'$.message_id') WHERE e.event_id>? AND e.type='message.created'
            AND m.role='assistant' AND json_type(e.payload,'$.provider') IS NOT NULL ORDER BY e.event_id LIMIT 1""",
            (row["event_id"],)).fetchone()
        if reply:
            key = db.execute("""INSERT INTO board_requests(platform,content,received_at,state,reply_id)
                VALUES(?,?,?,'processed',?)""", (row["channel"] or "web", row["content"], row["timestamp"], reply["id"])).lastrowid
            link(db, key, row["event_id"], reply["event_id"])


def received(db, platform, content, binding=None, remote_id=None):
    key = db.execute("""INSERT INTO board_requests(platform,content,received_at,state,binding,remote_id)
        VALUES(?,?,?,'received',?,?)""", (platform, content, store.now(), binding, remote_id)).lastrowid
    store.event(db, "board.received", {"request": key})
    return key


def link(db, key, first_event, last_event):
    events = db.execute("""SELECT type,payload FROM events WHERE event_id>? AND event_id<=?
        AND type IN ('move.updated','savings.progress','savings.requested','mission.started','gym.cancellation_requested')
        ORDER BY event_id""", (first_event, last_event))
    scope = None
    gym = False
    for event in events:
        data = json.loads(event["payload"])
        if event["type"] == "move.updated" and data.get("plan_number"):
            scope = ("move", data["plan_number"])
        elif event["type"] in ("savings.progress", "savings.requested") and data.get("run_id"):
            scope = ("savings", data["run_id"])
        elif event["type"] in ("mission.started","gym.cancellation_requested"):
            gym = True
    if gym or scope:
        scope = scope or ("gym", 1)
        db.execute("UPDATE board_requests SET workflow=?,workflow_id=?,includes_gym=? WHERE id=?", (*scope, gym, key))


def processed(db, key, first_event, reply_id, route):
    upper = db.execute("SELECT MAX(event_id) FROM events").fetchone()[0]
    link(db, key, first_event, upper)
    db.execute("UPDATE board_requests SET reply_id=?,state='processed' WHERE id=?", (reply_id, key))
    if route:
        model = getattr(route, "_request_model", None)
        detail = f"POST /v1/responses · Intent: {route.intent}" + (f" · Model: {model}" if model else "")
    else:
        detail = "Local rules handled the message. No successful model response was used."
    operation(db, "request", key, "OpenAI", "Route Message", detail,
              "OpenAI" if route else "Local Rules", getattr(route, "_request_ms", None))


def operation(db, workflow, key, sponsor, title, detail, provider, duration_ms=None, *, traced=False, ledger=None):
    if key is None:
        return
    db.execute("""INSERT INTO board_operations(workflow,workflow_id,sponsor,title,detail,provider,stamp,
        duration_ms,traced,ledger) VALUES(?,?,?,?,?,?,?,?,?,?)""", (workflow, key, sponsor, title, detail,
        provider, store.now(), duration_ms, bool(traced), json.dumps(ledger) if ledger is not None else None))
    store.event(db, "board.operation", {"sponsor": sponsor})


def scanned(db, scope, key, rows, matches, provider, duration_ms=None, traced=False):
    if scope == "move":
        included = {(s["account"],s["merchant"]):s["kind"] for s in matches}
        ledger = [dict(merchant=r["merchant"], posted_on=r["posted_on"], amount_cents=r["amount_cents"],
                       currency=r["currency"], result=included.get((r["account_id"],r["merchant"]), "no match")) for r in rows]
    else:
        included = {(s["account_id"],s["merchant"]) for s in matches}
        ledger = [dict(merchant=name, posted_on=day, amount_cents=cents, currency="USD",
                       result="recurring merchant" if (account,name) in included else "no match")
                  for account,name,cents,day in rows]
    operation(db, scope, key, "smol Machines", "Scan Transactions",
              f"Scanned {len(rows)} ledger entries and matched {len(matches)} recurring services.",
              provider, duration_ms, traced=traced, ledger=ledger)


def whatsapp_update(db, workflow, run_id, stage, text, *, message_id=None):
    """Store one outbound milestone per requesting WhatsApp conversation."""
    requests = db.execute("""SELECT DISTINCT binding FROM board_requests
        WHERE platform IN ('whatsapp','whatsapp_business') AND binding IS NOT NULL AND
        ((workflow=? AND workflow_id=?) OR (?='gym' AND includes_gym=1))""",
        (workflow, run_id, workflow))
    for (binding,) in requests:
        key = f"run-update:{workflow}:{run_id}:{stage}"
        queued = db.execute("""INSERT INTO photon_replies(binding,event_id,message_id)
            VALUES(?,?,?) ON CONFLICT DO NOTHING""", (binding, key, key)).rowcount
        if queued:
            mid = message_id or store.message(db, "assistant", text)
            db.execute("UPDATE photon_replies SET reply_id=? WHERE binding=? AND message_id=?", (mid,binding,key))
            store.event(db, "message.created", {"message_id": mid, "channel": "photon", "stage": stage})


def feed(db):
    return [dict(row) for row in db.execute("""SELECT id,platform,content,received_at,state,workflow,workflow_id
        FROM board_requests WHERE platform!='web' OR reply_id IS NULL OR reply_id>?
        ORDER BY id DESC LIMIT 30""", (store.local_chat_cutoff(db),))]


def detail(db, request_id):
    from backend import moving, savings_activity
    req = db.execute("""SELECT r.*,m.content AS reply FROM board_requests r
        LEFT JOIN messages m ON m.id=r.reply_id WHERE r.id=?
        AND (r.platform!='web' OR r.reply_id IS NULL OR r.reply_id>?)""", (request_id,store.local_chat_cutoff(db))).fetchone()
    if not req:
        return None
    logs = []
    for row in db.execute("""SELECT sponsor,title,detail,provider,stamp,duration_ms,traced,ledger,
        (SELECT p.duration_ms FROM board_operations p WHERE p.workflow=o.workflow AND p.workflow_id!=o.workflow_id
         AND p.provider=o.provider AND p.title=o.title AND p.id<o.id AND p.duration_ms IS NOT NULL
         ORDER BY p.id DESC LIMIT 1) AS previous_ms FROM board_operations o
        WHERE (workflow='request' AND workflow_id=?) OR (workflow=? AND workflow_id=?)
        OR (? AND workflow='gym' AND workflow_id=1) ORDER BY id""",
        (request_id, req["workflow"], req["workflow_id"], req["includes_gym"])):
        logs.append(dict(row, ledger=json.loads(row["ledger"]) if row["ledger"] is not None else None))
    delivery = db.execute("SELECT state FROM photon_replies WHERE binding=? AND message_id=?",
                          (req["binding"], req["remote_id"])).fetchone()
    gym_result = db.execute("""SELECT amount_cents FROM financial_results
        WHERE mission_id=? AND kind='annual_savings'""", (store.MISSION,)).fetchone() if req["includes_gym"] else None
    return dict(id=request_id, includes_gym=bool(req["includes_gym"]), gym_annual_cents=gym_result[0] if gym_result else None,
                reply=req["reply"], delivery=delivery[0] if delivery else None, operations=logs,
                photon_inbound_verified=bool(req["binding"] and req["remote_id"]),
                savings=savings_activity.latest(db, req["workflow_id"]) if req["workflow"]=="savings" else None,
                move=moving.latest(db, req["workflow_id"]) if req["workflow"]=="move" else None)
