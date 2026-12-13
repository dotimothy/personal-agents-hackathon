"""Keep actual merchant screenshots for the latest cancellation attempt."""
from contextlib import contextmanager
from contextvars import ContextVar
from backend import board_log, store
from backend.integrations import scan_tracing

_context = ContextVar("merchant_order", default=None)


@contextmanager
def order(workflow, key, services):
    token = _context.set((workflow, key, services))
    try:
        with scan_tracing.measure(workflow + ".merchant_session") as session:
            yield
    finally:
        _context.reset(token)
        with store.database(write=True) as db:
            board_log.operation(db, workflow, key, "Notte", "Merchant Session", services,
                                "Browser Worker", session.ms, traced=session.traced)


def action(provider, title, detail):
    scope = _context.get()
    if scope:
        with store.database(write=True) as db:
            board_log.operation(db, scope[0], scope[1], "Notte", title, detail + " · " + scope[2], provider)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS browser_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, started_at TEXT NOT NULL, ended_at TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS browser_video (
        id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL REFERENCES browser_sessions(id) ON DELETE CASCADE,
        stamp TEXT NOT NULL,image BLOB NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS cancellation_frames (
        id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL, stage TEXT NOT NULL,
        created_at TEXT NOT NULL, image BLOB NOT NULL)""")


def begin(db):
    db.execute("DELETE FROM cancellation_frames")


def capture(provider, stage, page):
    image = page.locator("main").screenshot(type="jpeg", quality=72, timeout=5000)
    with store.database(write=True) as db:
        row = db.execute("INSERT INTO cancellation_frames(provider,stage,created_at,image) VALUES(?,?,?,?)",
                         (provider, stage, store.now(), image))
        scope = _context.get()
        if scope:
            board_log.operation(db, scope[0], scope[1], "Notte", stage, "Captured the merchant page for " + scope[2] + ".", provider)
        store.event(db, "browser.page", {"frame_id": row.lastrowid, "provider": provider, "stage": stage})


def frames(db):
    return [dict(row) for row in db.execute("SELECT id,provider,stage,created_at FROM cancellation_frames ORDER BY id")]


@contextmanager
def watch(page, provider):
    """Publish bounded recordings of the controlled merchant tab, without exposing CDP access."""
    import base64
    import time
    from playwright.sync_api import Error

    with store.database(write=True) as db:
        session_id = db.execute("INSERT INTO browser_sessions(provider,started_at) VALUES(?,?)",
                                (provider, store.now())).lastrowid
        db.execute("DELETE FROM browser_sessions WHERE id<=?", (session_id-4,))
        store.event(db, "browser.opened", {"session": session_id})
    cdp = None
    previous = 0.0

    def store_frame(image):
        with store.database(write=True) as db:
            db.execute("INSERT INTO browser_video(session_id,stamp,image) VALUES(?,?,?)",
                       (session_id, store.now(), image))
            db.execute("""DELETE FROM browser_video WHERE session_id=? AND id NOT IN
                (SELECT id FROM browser_video WHERE session_id=? ORDER BY id DESC LIMIT 90)""",
                       (session_id, session_id))

    def capture_screen():
        try:
            store_frame(page.screenshot(type="jpeg", quality=65, timeout=2500))
        except Error:
            pass

    def receive(frame):
        nonlocal previous
        now = time.monotonic()
        if now - previous >= 0.08:
            store_frame(base64.b64decode(frame["data"]))
            previous = now
        cdp.send("Page.screencastFrameAck", {"sessionId": frame["sessionId"]})

    try:
        capture_screen()
        try:
            cdp = page.context.new_cdp_session(page)
            cdp.on("Page.screencastFrame", receive)
            cdp.send("Page.startScreencast", {"format":"jpeg","quality":65,"maxWidth":900,"maxHeight":650})
        except Error:
            pass
        yield
    finally:
        if cdp:
            try:
                cdp.send("Page.stopScreencast")
                cdp.detach()
            except Error:
                pass
        capture_screen()
        with store.database(write=True) as db:
            db.execute("UPDATE browser_sessions SET ended_at=? WHERE id=?", (store.now(),session_id))
            store.event(db, "browser.closed", {"session":session_id})


def latest_session(db):
    row = db.execute("""SELECT id,provider,ended_at IS NULL AND
        julianday('now')-julianday(started_at)<4.0/1440 AS active FROM browser_sessions
        ORDER BY id DESC LIMIT 1""").fetchone()
    if not row:
        return None
    frames = [dict(f) for f in db.execute(
        "SELECT id,stamp FROM browser_video WHERE session_id=? ORDER BY id", (row["id"],))]
    return dict(row, active=bool(row["active"]), frames=frames)
