"""One immediate, city-scoped demo move, approved and verified through the linked conversation."""
import json
import re
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from backend import board_log, browser_activity, discovery, gym_browser, store
from backend.integrations import scan_tracing, smol_scan

CITY = "San José, California"
CITY_PATTERN = re.compile(r"\bsan jos[eé]\b", re.I)
REQUEST = re.compile(r"\b(?:i(?:’m|'m| am) moving|we(?:’re|'re| are) moving|moving (?:to|now)|my move|old (?:place|home|address)|new (?:place|home|address)|relocat(?:e|ing))\b", re.I)
DECIDE = re.compile(r"(Approve|Decline|Enroll) Move (#[1-9][0-9]*|[0-9a-f]{8})", re.I)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS move_orders (
        id TEXT PRIMARY KEY, binding TEXT NOT NULL, status TEXT NOT NULL, city TEXT, effective TEXT NOT NULL,
        scanned INTEGER NOT NULL DEFAULT 0, executor TEXT, services TEXT NOT NULL DEFAULT '[]',
        expires INTEGER, created_at TEXT NOT NULL)""")
    if "plan_number" not in {row[1] for row in db.execute("PRAGMA table_info(move_orders)")}:
        db.execute("ALTER TABLE move_orders ADD COLUMN plan_number INTEGER")
        db.execute("UPDATE move_orders SET plan_number=rowid")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS move_plan_numbers ON move_orders(plan_number)")



def latest(db, plan_number=None):
    row = db.execute("SELECT * FROM move_orders WHERE (? IS NULL OR plan_number=?) ORDER BY rowid DESC LIMIT 1",
                     (plan_number, plan_number)).fetchone()
    if row:
        history = [dict(item) for item in db.execute("""SELECT timestamp AS updated_at,
            json_extract(payload,'$.state') AS status FROM events WHERE user_id=? AND type='move.updated'
            AND json_extract(payload,'$.plan_number')=? ORDER BY event_id""", (store.USER, row["plan_number"]))]
        return dict(plan_number=row["plan_number"], updated_at=history[-1]["updated_at"] if history else row["created_at"],
                    city=row["city"], status=row["status"], date=row["effective"], checked=row["scanned"],
                    executor=row["executor"], services=json.loads(row["services"]), timeline=history,
                    channel="web" if row["binding"] == "web" else "photon")


def progress(db, row, state, **extra):
    store.event(db, "move.updated", {"state": state, "plan_number": row["plan_number"], **extra})


def services(row):
    return sorted({s["kind"] for s in json.loads(row["services"]) if s["kind"] in ("internet", "electricity")})


def enrollment(row):
    if not row["city"]:
        return ("The merchant confirmed the old home service end orders. If you also want new service, "
                "reply with the destination city. This demo supports San José, California.")
    terms = {"internet": "internet at $69.99/month", "electricity": "electricity at $0.25/kWh"}
    plans = " and ".join(terms[s] for s in services(row))
    return (f"The demo merchant confirmed the old {' and '.join(services(row))} end orders for {row['effective']}. "
            f"To enroll in {plans} in {CITY} with $0 setup fees, reply “Enroll Move #{row['plan_number']}” within 10 minutes.")

def queue_enrollment(db, row):
    if not row["city"] or not store.demo_auto_approve(db):
        return enrollment(row)
    db.execute("UPDATE move_orders SET status='enrollment_queued', expires=unixepoch()+600 WHERE id=?", (row["id"],))
    progress(db, row, "enrollment_queued", approval="demo")
    return f"The old service end orders are confirmed. Demo auto-approval queued new service in {row['city']}."


def review(row):
    return (f"I checked all {row['scanned']} demo transactions. I can end the old "
            f"{' and '.join(services(row))} service effective {row['effective']} for $0 in cancellation fees. "
            "I’ll confirm the old services have ended before offering new enrollment. Gym, streaming and cloud stay in place. "
            f"Within 10 minutes, reply “Approve Move #{row['plan_number']}” or “Decline Move #{row['plan_number']}”.")


def message(db, content, binding, intent=False):
    decision = DECIDE.fullmatch(content.strip())
    row = db.execute("SELECT * FROM move_orders WHERE binding=? ORDER BY rowid DESC LIMIT 1", (binding,)).fetchone()
    if decision:
        if not row or decision[2].lower() not in (f"#{row['plan_number']}", row["id"][:8]) or row["status"] not in ("review","old_cancelled"):
            return "There is no matching move plan awaiting your approval."
        action = decision[1].lower()
        if row["status"] == "old_cancelled" and (action != "enroll" or not row["city"]):
            return enrollment(row)
        if row["status"] == "review" and action == "enroll":
            return review(row)
        state = {"approve":"queued","enroll":"enrollment_queued","decline":"declined"}[action]
        changed = db.execute("UPDATE move_orders SET status=? WHERE id=? AND expires>unixepoch()",
                             (state, row["id"])).rowcount
        if not changed:
            return "The move approval expired. Ask me to review your move again."
        progress(db, row, state)
        return "I’ve queued the approved service changes. I’ll check the merchant record and message you." if state != "declined" else "I’ve closed the move plan."
    city = CITY_PATTERN.search(content)
    city_only = re.fullmatch(r"san jos[eé](?:,?\s+(?:ca|california))?[.!]?", content.strip(), re.I)
    if not intent and not city_only and not (row and row["status"] == "needs_city" and city):
        return None
    if row and row["status"] == "old_cancelled":
        if city:
            db.execute("UPDATE move_orders SET city=? WHERE id=?", (CITY,row["id"]))
            row = db.execute("SELECT * FROM move_orders WHERE id=?", (row["id"],)).fetchone()
            progress(db, row, "old_cancelled")
        db.execute("UPDATE move_orders SET expires=unixepoch()+600 WHERE id=?", (row["id"],))
        return queue_enrollment(db, row)
    if row and row["status"] in ("queued", "executing", "enrollment_queued", "enrolling", "completed", "paused"):
        return {"enrolling":"I’m verifying the new enrollment.", "enrollment_queued":"New enrollment is queued.", "queued":"Your approved cancellations are queued.", "executing":"I’m scheduling and verifying the approved services.",
                "completed":"The merchant confirmed the old-service end orders and new-service enrollments.",
                "paused":"The merchant check needs review. I haven’t repeated the order."}[row["status"]]
    if row and row["status"] in ("needs_city","review") and city and services(row):
        db.execute("UPDATE move_orders SET status='review',city=?,expires=unixepoch()+600 WHERE id=?", (CITY,row["id"]))
        progress(db, row, "review")
        return review(row)
    if row and row["status"] == "scanning":
        if city:
            db.execute("UPDATE move_orders SET city=? WHERE id=?", (CITY,row["id"]))
        return "I’m checking the full ledger for services tied to your old place."
    if row and row["status"] == "review":
        db.execute("UPDATE move_orders SET expires=unixepoch()+600 WHERE id=?", (row["id"],))
        return review(row)
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    new_plan = db.execute("INSERT INTO move_orders(id,binding,status,city,effective,created_at,plan_number) SELECT ?,?,'scanning',?,?,?,COALESCE(MAX(plan_number),0)+1 FROM move_orders RETURNING plan_number",
               (uuid.uuid4().hex, binding, CITY if city else None, today, store.now())).fetchone()
    store.event(db,"move.requested",{})
    progress(db, new_plan, "scanning")
    return ("I’ll scan all your demo transactions for services to move to San José today." if city else
            "I’ll scan all your demo transactions for services tied to your old home and send the cancellation plan.")


def notify(db, row, text):
    mid = store.message(db,"assistant",text)
    store.event(db,"message.created",{"message_id":mid,"channel":"web" if row["binding"]=="web" else "photon"})
    if row["binding"] != "web":
        key = f"move:{mid}"
        db.execute("INSERT INTO photon_replies(binding,event_id,message_id,reply_id) VALUES(?,?,?,?)",
                   (row["binding"],key,key,mid))


def resume_requested_review(db):
    """Continue a saved, unsubmitted move under the demo's request-based approval policy."""
    if not store.demo_auto_approve(db):
        return False
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    row = db.execute("""SELECT * FROM move_orders m WHERE status='review' AND effective=? AND scanned>0
        AND NOT EXISTS (SELECT 1 FROM move_orders n WHERE n.binding=m.binding AND n.rowid>m.rowid)
        ORDER BY rowid LIMIT 1""", (today,)).fetchone()
    if row is None or not services(row):
        return False
    db.execute("UPDATE move_orders SET status='queued', expires=unixepoch()+600 WHERE id=?", (row["id"],))
    progress(db, row, "queued", approval="original_request")
    return True


def tick_locked():
    with store.database(write=True) as db:
        resume_requested_review(db)
        row = db.execute("""SELECT * FROM move_orders WHERE status IN ('scanning','queued','executing','enrollment_queued','enrolling')
                            ORDER BY rowid LIMIT 1""").fetchone()
        if not row:
            return
        state = row["status"]
        if state == "scanning":
            rows = [dict(r) for r in discovery.transactions(db, store.USER)]
        elif state in ("queued", "enrollment_queued"):
            active = "executing" if state == "queued" else "enrolling"
            if db.execute("SELECT unixepoch() >= ?",(row["expires"],)).fetchone()[0]:
                db.execute("UPDATE move_orders SET status=? WHERE id=?", ("review" if state=="queued" else "old_cancelled",row["id"]))
                notify(db,row,"Approval expired before dispatch. Ask me to review the move again.")
                progress(db, row, "review" if state == "queued" else "old_cancelled")
                return
            db.execute("UPDATE move_orders SET status=? WHERE id=?", (active,row["id"]))
            if state == "queued":
                browser_activity.begin(db)
            progress(db, row, active)
    if state == "scanning":
        with scan_tracing.measure("move.scan_ledger") as scan:
            found, executor = smol_scan.analyze_move(rows)
        with store.database(write=True) as db:
            board_log.scanned(db, "move", row["plan_number"], rows, found, executor, scan.ms, scan.traced)
            supported = any(s["kind"] in ("internet","electricity") for s in found)
            status = "review" if supported else "no_services"
            if supported and store.demo_auto_approve(db):
                status = "queued"
            db.execute("""UPDATE move_orders SET status=?,services=?,scanned=?,executor=?,expires=unixepoch()+600
                          WHERE id=?""", (status,json.dumps(found),len(rows),executor,row["id"]))
            updated = db.execute("SELECT * FROM move_orders WHERE id=?", (row["id"],)).fetchone()
            text = review(updated) if status=="review" else ("Which city are you moving to? Try San José for this demo."
                     if supported else "I checked the full ledger and found no supported recurring home service.")
            if status == "queued":
                text = f"I reviewed {len(rows)} transactions. Demo auto-approval queued the old home service cancellations with $0 fees."
            notify(db, updated, text)
            progress(db, row, status)
        return
    ending = state in ("queued", "executing")
    order = dict(action="end" if ending else "start", order=row["id"], address="Current Demo Home" if ending else row["city"], date=row["effective"], services=",".join(services(row)))
    if state in ("queued", "enrollment_queued"):
        try:
            with browser_activity.order("move", row["plan_number"], order["services"]):
                gym_browser.schedule_move(order, browser_activity.capture)
        except Exception:
            pass  # A submission may have committed. Reconcile through a fresh browser.
    with scan_tracing.measure("move.verify_order") as check:
        confirmed = gym_browser.verify_move(order)
    status = ("old_cancelled" if ending else "completed") if confirmed else "paused"
    with store.database(write=True) as db:
        db.execute("UPDATE move_orders SET status=?,expires=unixepoch()+600 WHERE id=?", (status,row["id"]))
        board_log.operation(db, "move", row["plan_number"], "Notte", "Verify Merchant Record",
                            f"Read /move/status for {order['services']}. " +
                            ("Merchant confirmed the order." if confirmed else "Merchant confirmation missing; workflow paused."),
                            "Independent Chromium", check.ms, traced=check.traced)
        progress(db, row, status)
        if status == "old_cancelled":
            notify(db,row,queue_enrollment(db, row))
            return
        notify(db,row, f"The demo merchant confirmed the old-service end orders and new enrollments for {CITY}, "
               f"effective {row['effective']}." if confirmed else
               "I paused the move because the independent merchant record did not confirm all service changes.")


def tick():
    import fcntl
    with open(str(store.path()) + ".move.lock", "a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        tick_locked()
