"""Keep actual merchant screenshots for the latest cancellation attempt."""
from backend import store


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
        store.event(db, "browser.page", {"frame_id": row.lastrowid, "provider": provider, "stage": stage})


def frames(db):
    return [dict(row) for row in db.execute("SELECT id,provider,stage,created_at FROM cancellation_frames ORDER BY id")]
