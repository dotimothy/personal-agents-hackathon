"""Ask once in the initiating conversation when user-requested work has settled."""
from backend import free_trials, store

QUESTION = "What would you like me to do next?"


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS workflow_followups (
        conversation TEXT PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES board_requests(id))""")


def track(db, request_id, after_event):
    started = db.execute("""SELECT 1 FROM events WHERE event_id>? AND user_id=? AND type IN
        ('savings.requested','move.updated','ticket.queued','gym.cancellation_requested','mission.approved',
         'demo.approved') LIMIT 1""", (after_event,store.USER)).fetchone()
    if started:
        db.execute("""INSERT INTO workflow_followups SELECT COALESCE(binding,'web'),id FROM board_requests WHERE id=?
            ON CONFLICT(conversation) DO UPDATE SET request_id=excluded.request_id""", (request_id,))


def notify_if_idle(db):
    pending = db.execute("SELECT conversation,request_id FROM workflow_followups").fetchall()
    if not pending:
        return
    # Approvals and blocked merchant actions still require attention. A promised refund has no
    # executable follow-up until settlement evidence arrives.
    busy = db.execute("""SELECT EXISTS(SELECT 1 FROM savings_runs WHERE finished_at IS NULL)
        OR EXISTS(SELECT 1 FROM requested_scans)
        OR EXISTS(SELECT 1 FROM mission WHERE status NOT IN ('waiting','completed','rejected'))
        OR EXISTS(SELECT 1 FROM move_orders WHERE status NOT IN ('old_cancelled','completed','declined','no_services')
            AND rowid IN (SELECT MAX(rowid) FROM move_orders GROUP BY binding))
        OR EXISTS(SELECT 1 FROM concert_cancellations WHERE state IN ('requested','verifying','paused'))
        OR EXISTS(SELECT 1 FROM free_trials WHERE state IN ('verifying','paused'))
        OR EXISTS(SELECT 1 FROM local_mail_cases WHERE status='awaiting_merchant')
        OR EXISTS(SELECT 1 FROM photon_incoming)""").fetchone()[0]
    if busy or free_trials.next_due(db):
        return
    for conversation, request_id in pending:
        # Let the result arrive before asking the next question on the same channel.
        if conversation != "web" and db.execute("""SELECT 1 FROM photon_replies
                WHERE binding=? AND state IN ('pending','sending') LIMIT 1""", (conversation,)).fetchone():
            continue
        db.execute("DELETE FROM workflow_followups WHERE conversation=?", (conversation,))
        mid = store.message(db, "assistant", QUESTION)
        channel = "web" if conversation == "web" else "photon"
        store.event(db,"message.created",{"message_id":mid,"channel":channel,"stage":"workflow.idle"})
        if channel == "photon":
            key = f"workflow-idle:{request_id}"
            db.execute("INSERT INTO photon_replies(binding,event_id,message_id,reply_id) VALUES(?,?,?,?)",
                       (conversation,key,key,mid))
