"""One authorized cancellation for the synthetic John Summit order."""
import fcntl
import re

from backend import gym_browser, store

SOURCE = "demo_john_summit"
MERCHANT = "Nightline Tickets · John Summit"
MENTION = re.compile(r"\bjohn summit\b|\bconcert tickets?\b", re.I)
CANCEL = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?(?:(?:try to|go ahead and) )?"
    r"(?:cancel|refund) (?:my |the |that )?(?:john summit(?: concert)?(?: tickets?)?|concert tickets?(?: for john summit)?)"
    r"(?: too)?[.!?]*", re.I)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS concert_cancellations (
        source_id TEXT PRIMARY KEY, binding TEXT, price_cents INTEGER NOT NULL,
        state TEXT NOT NULL, receipt TEXT)""")


def status(db):
    row = db.execute("SELECT * FROM concert_cancellations WHERE source_id=?", (SOURCE,)).fetchone()
    if row is None:
        return "Your John Summit ticket is booked."
    if row["state"] == "cancelled":
        return f"John Summit ticket cancelled. ${row['price_cents'] / 100:,.2f} refund pending."
    if row["state"] == "paused":
        return "Ticket cancellation unconfirmed. $0 refunded."
    return "Checking whether the John Summit ticket qualifies for a full refund."


def request(db, binding=None):
    charge = db.execute("""SELECT amount_cents FROM transactions WHERE user_id=? AND source_id=?
        AND merchant=? AND currency='USD' AND amount_cents>0""", (store.USER,SOURCE,MERCHANT)).fetchone()
    if not charge:
        return "I couldn’t match the John Summit ticket to a posted purchase."
    inserted = db.execute("INSERT OR IGNORE INTO concert_cancellations VALUES(?,?,?,'queued',NULL)",
                          (SOURCE,binding,charge[0])).rowcount
    if inserted:
        store.event(db,"ticket.queued",{"source_id":SOURCE})
    return status(db)


def tick():
    with open(str(store.path()) + ".ticket.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        with store.database(write=True) as db:
            row = db.execute("SELECT * FROM concert_cancellations WHERE state IN ('queued','verifying')").fetchone()
            if not row:
                return
            submit = row["state"] == "queued"
            if submit:
                db.execute("UPDATE concert_cancellations SET state='verifying' WHERE source_id=?", (SOURCE,))
                store.event(db,"ticket.verifying",{"source_id":SOURCE})
        if submit:
            try:
                gym_browser.cancel_concert_ticket(row["price_cents"])
            except Exception:
                pass  # Submission can commit before a browser connection is lost.
        receipt = gym_browser.verified_concert_ticket(row["price_cents"])
        with store.database(write=True) as db:
            state = "cancelled" if receipt else "paused"
            db.execute("UPDATE concert_cancellations SET state=?,receipt=? WHERE source_id=?", (state,receipt,SOURCE))
            store.event(db,"ticket."+state,{"source_id":SOURCE,"merchant_receipt":receipt})
            mid = store.message(db,"assistant",status(db))
            store.event(db,"message.created",{"message_id":mid,"channel":"photon" if row["binding"] else "web"})
            if row["binding"]:
                from backend.integrations import photon_gateway
                photon_gateway.initialize(db)
                key = "ticket:" + SOURCE
                db.execute("INSERT OR IGNORE INTO photon_replies(binding,event_id,message_id,reply_id) VALUES(?,?,?,?)",
                           (row["binding"],key,key,mid))
