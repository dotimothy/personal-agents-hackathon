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
