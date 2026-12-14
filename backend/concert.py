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

ATTENDANCE_QUESTION = "Are you still going to John Summit?"
WHICH_EVENT = "Which event can’t you attend?"
CANNOT_ATTEND = re.compile(
    r"(?:(?:no|actually|sorry)[, ]+)?(?:i |we )?(?:can'?t|cannot|can no longer|won'?t be able to|am unable to) "
    r"(?:go|attend|make it)(?: anymore)?(?: (?:to |to see |see )?(?:the |my )?"
    r"(?P<event>john summit(?: show| concert)?|concert|show))?(?: anymore| after all)?"
    r"(?:[,; ]+(?:please )?cancel (?:it|my ticket|the ticket))?[.!]*", re.I)


def reply(db, content, binding, request_id):
    normalized = " ".join(content.replace("’", "'").split())
    if CANCEL.fullmatch(normalized):
        return request(db, binding)
    attendance = CANNOT_ATTEND.fullmatch(normalized)
    if not attendance and not MENTION.search(normalized):
        return None
    previous = db.execute("""SELECT m.content FROM board_requests r JOIN messages m ON m.id=r.reply_id
        WHERE r.binding IS ? AND r.id<? AND r.state='processed' AND (r.platform!='web' OR m.id>?)
        ORDER BY r.id DESC LIMIT 1""", (binding, request_id, store.local_chat_cutoff(db))).fetchone()
    prior = previous[0] if previous else ""
    if attendance:
        if "john summit" in normalized.lower() or prior.endswith(ATTENDANCE_QUESTION) or prior.startswith("Your John Summit ticket is booked."):
            return request(db, binding)
        return WHICH_EVENT
    if prior == WHICH_EVENT and re.fullmatch(r"(?:the )?john summit(?: concert| show)?[.!]?", normalized, re.I):
        return request(db, binding)
    return status(db)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ticket_refunds (
        source_id TEXT PRIMARY KEY, receipt TEXT NOT NULL UNIQUE, amount_cents INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS concert_cancellations (
        source_id TEXT PRIMARY KEY, binding TEXT, price_cents INTEGER NOT NULL,
        state TEXT NOT NULL, receipt TEXT)""")


def board_state(db):
    row = db.execute("SELECT state FROM concert_cancellations WHERE source_id=?", (SOURCE,)).fetchone()
    return row["state"] if row and row["state"] != "queued" else "booked"


def status(db):
    row = db.execute("SELECT * FROM concert_cancellations WHERE source_id=?", (SOURCE,)).fetchone()
    if row is None or row["state"] == "queued":
        return "Your John Summit ticket is booked."
    if row["state"] == "cancelled":
        if db.execute("SELECT 1 FROM ticket_refunds WHERE source_id=? AND receipt=?", (SOURCE,row["receipt"])).fetchone():
            return f"John Summit ticket cancelled. Your ${row['price_cents'] / 100:,.2f} demo refund posted to the original payment method."
        return f"John Summit ticket cancelled. ${row['price_cents'] / 100:,.2f} refund pending."
    if row["state"] == "paused":
        return "Ticket cancellation unconfirmed. $0 refunded."
    return "Checking whether the John Summit ticket qualifies for a full refund."


def request(db, binding=None):
    charge = db.execute("""SELECT amount_cents FROM transactions WHERE user_id=? AND source_id=?
        AND merchant=? AND currency='USD' AND amount_cents>0""", (store.USER,SOURCE,MERCHANT)).fetchone()
    if not charge:
        return "I couldn’t match the John Summit ticket to a posted purchase."
    inserted = db.execute("""INSERT INTO concert_cancellations VALUES(?,?,?,'requested',NULL)
        ON CONFLICT(source_id) DO UPDATE SET binding=excluded.binding,price_cents=excluded.price_cents,state='requested'
        WHERE concert_cancellations.state='queued'""",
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
            row = db.execute("SELECT * FROM concert_cancellations WHERE state IN ('requested','verifying') OR (state='cancelled' AND source_id NOT IN (SELECT source_id FROM ticket_refunds))").fetchone()
            if not row:
                return
            submit = row["state"] == "requested"
            if submit:
                db.execute("UPDATE concert_cancellations SET state='verifying' WHERE source_id=?", (SOURCE,))
                store.event(db,"ticket.verifying",{"source_id":SOURCE})
        if submit:
            try:
                gym_browser.cancel_concert_ticket(row["price_cents"])
            except Exception:
                pass  # Submission can commit before a browser connection is lost.
        credit = gym_browser.verified_concert_ticket(row["price_cents"], posted=True)
        if row["state"] == "cancelled" and (not credit or credit != row["receipt"]):
            return
        receipt = credit or gym_browser.verified_concert_ticket(row["price_cents"])
        with store.database(write=True) as db:
            state = "cancelled" if receipt else "paused"
            db.execute("UPDATE concert_cancellations SET state=?,receipt=? WHERE source_id=?", (state,receipt,SOURCE))
            store.event(db,"ticket."+state,{"source_id":SOURCE,"merchant_receipt":receipt})
            if credit:
                db.execute("INSERT OR IGNORE INTO ticket_refunds VALUES(?,?,?)", (SOURCE,credit,row["price_cents"]))
                store.event(db,"ticket.refunded",{"source_id":SOURCE,"merchant_receipt":credit,"amount_cents":row["price_cents"]})
            mid = store.message(db,"assistant",status(db))
            store.event(db,"message.created",{"message_id":mid,"channel":"photon" if row["binding"] else "web"})
            if row["binding"]:
                from backend.integrations import photon_gateway
                photon_gateway.initialize(db)
                key = ("ticket-refund:" if credit else "ticket:") + SOURCE
                db.execute("INSERT OR IGNORE INTO photon_replies(binding,event_id,message_id,reply_id) VALUES(?,?,?,?)",
                           (row["binding"],key,key,mid))
