"""Cancel recorded synthetic trials inside the demo's three-day renewal window."""
import fcntl
import json
import os
from datetime import timedelta
from pathlib import Path

from backend import board_log, deal_scan, gym_browser, store


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS free_trials (
        source_id TEXT PRIMARY KEY, merchant TEXT NOT NULL, ends_on TEXT NOT NULL, monthly_cents INTEGER NOT NULL,
        state TEXT NOT NULL DEFAULT 'active', receipt TEXT, run_id INTEGER)""")
    fixture = Path(__file__).resolve().parents[1] / "data/demo_trials.json"
    for trial in json.loads(fixture.read_text()):
        db.execute("""INSERT OR IGNORE INTO free_trials(source_id,merchant,ends_on,monthly_cents)
                      VALUES(:source_id,:merchant,:ends_on,:monthly_cents)""", trial)


def snapshot(db):
    return [dict(r) for r in db.execute("""SELECT f.source_id,f.merchant,f.ends_on,f.monthly_cents,f.state,f.receipt
        FROM free_trials f JOIN transactions t ON t.source_id=f.source_id AND t.user_id=? AND t.merchant=f.merchant
        ORDER BY f.ends_on""", (store.USER,))]


def tick():
    with open(str(store.path()) + ".trials.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        with store.database(write=True) as db:
            row = db.execute("SELECT * FROM free_trials WHERE state='verifying' ORDER BY ends_on LIMIT 1").fetchone()
            submit = row is None
            if submit:
                if not store.demo_auto_approve(db):
                    return
                run = db.execute("SELECT id FROM savings_runs WHERE user_id=? ORDER BY id DESC LIMIT 1",
                                 (store.USER,)).fetchone()
                if not run and os.getenv("RECOUP_DEMO_WAIT") == "1":
                    return
                row = db.execute("""SELECT f.* FROM free_trials f JOIN transactions t ON t.source_id=f.source_id
                    WHERE t.user_id=? AND t.merchant=f.merchant AND t.amount_cents=0 AND t.currency='USD'
                    AND f.state='active' AND f.ends_on BETWEEN ? AND ? ORDER BY f.ends_on LIMIT 1""",
                    (store.USER,deal_scan.DEMO_DATE.isoformat(),(deal_scan.DEMO_DATE+timedelta(days=3)).isoformat())).fetchone()
                if not row:
                    return
                db.execute("UPDATE free_trials SET state='verifying',run_id=? WHERE source_id=?",
                           (run[0] if run else None,row["source_id"]))
                store.event(db,"trial.cancellation_requested",{"source_id":row["source_id"]})
        if submit:
            try:
                gym_browser.cancel_trial(row)
            except Exception:
                pass  # A lost response can follow a committed submission. Only read back.
        receipt = gym_browser.verified_trial(row)
        with store.database(write=True) as db:
            state = "cancelled" if receipt else "paused"
            db.execute("UPDATE free_trials SET state=?,receipt=? WHERE source_id=?", (state,receipt,row["source_id"]))
            store.event(db, "trial."+state, {"source_id":row["source_id"], "receipt":receipt})
            text = (f"{row['merchant']} confirmed your free trial was cancelled before the "
                    f"${row['monthly_cents']/100:.2f}/month renewal on {row['ends_on']}." if receipt else
                    f"I paused the {row['merchant']} trial cancellation because the merchant did not confirm it.")
            run_id = db.execute("SELECT run_id FROM free_trials WHERE source_id=?", (row["source_id"],)).fetchone()[0]
            if run_id:
                board_log.whatsapp_update(db, "savings", run_id, row["source_id"], text)
