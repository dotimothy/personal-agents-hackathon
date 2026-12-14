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


# A named end order is narrower than a move. Match the complete command so
# questions, exclusions and requests for a different service never widen it.
INTERNET = r"(?:demo internet|internet|broadband|wi[ -]?fi)"
ELECTRICITY = r"(?:river city electric|electricity|electric|power)"
SERVICE_NAME = rf"(?:{INTERNET}|{ELECTRICITY})"
SERVICE_TARGET = rf"(?:(?:my|our|the|old|current|home) )*{SERVICE_NAME}(?: (?:service|subscription|plan|account|bill))?"
CANCEL_SERVICE = re.compile(
    rf"(?:(?:please|can you|could you|would you|go ahead and|i want to|i need to) )*"
    rf"(?:cancel|disconnect|terminate|end|stop) (?P<targets>{SERVICE_TARGET}(?: (?:and|&) {SERVICE_TARGET})?)"
    r"(?: (?:at|for) (?:my |our |the )?(?:old |current )?(?:home|place|address))?(?: please)?[.!?]*", re.I)
SWITCH_INTERNET = re.compile(rf"(?:(?:can you|please|could you) )*switch (?:my |our |the )?{INTERNET}(?: plan| service)?[.!?]*", re.I)


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS move_orders (
        id TEXT PRIMARY KEY, binding TEXT NOT NULL, status TEXT NOT NULL, city TEXT, effective TEXT NOT NULL,
        scanned INTEGER NOT NULL DEFAULT 0, executor TEXT, services TEXT NOT NULL DEFAULT '[]',
        expires INTEGER, created_at TEXT NOT NULL)""")
    if "plan_number" not in {row[1] for row in db.execute("PRAGMA table_info(move_orders)")}:
        db.execute("ALTER TABLE move_orders ADD COLUMN plan_number INTEGER")
        db.execute("UPDATE move_orders SET plan_number=rowid")
    if "requested_services" not in {row[1] for row in db.execute("PRAGMA table_info(move_orders)")}:
        db.execute("ALTER TABLE move_orders ADD COLUMN requested_services TEXT")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS move_plan_numbers ON move_orders(plan_number)")



def old_monthly_cost(items):
    bills = [s for s in items if s["kind"] in ("electricity", "internet")]
    if not bills or len({s["kind"] for s in bills}) != len(bills):
        return None
    if any(type(s.get("last_amount_cents")) is not int or s["last_amount_cents"] <= 0 for s in bills):
        return None
    return sum(s["last_amount_cents"] for s in bills)


def cancellation_total(row):
    cents = old_monthly_cost(json.loads(row["services"]))
    return "" if cents is None else f"${cents / 100:,.2f}/month in estimated old-home bills avoided. "


def latest(db, plan_number=None):
    row = db.execute("SELECT * FROM move_orders WHERE (? IS NULL OR plan_number=?) ORDER BY rowid DESC LIMIT 1",
                     (plan_number, plan_number)).fetchone()
    if row:
        history = [dict(item) for item in db.execute("""SELECT timestamp AS updated_at,
            json_extract(payload,'$.state') AS status FROM events WHERE user_id=? AND type='move.updated'
            AND json_extract(payload,'$.plan_number')=? ORDER BY event_id""", (store.USER, row["plan_number"]))]
        items = json.loads(row["services"])
        confirmed = row["status"] in ("old_cancelled", "enrollment_queued", "enrolling", "completed") or any(
            step["status"] == "old_cancelled" for step in history)
        return dict(plan_number=row["plan_number"], updated_at=history[-1]["updated_at"] if history else row["created_at"],
                    city=row["city"], status=row["status"], date=row["effective"], checked=row["scanned"],
                    executor=row["executor"], services=items, timeline=history,
                    estimated_old_monthly_avoided_cents=old_monthly_cost(items) if confirmed else None,
                    channel="web" if row["binding"] == "web" else "photon")


def progress(db, row, state, **extra):
    store.event(db, "move.updated", {"state": state, "plan_number": row["plan_number"], **extra})


def services(row):
    return sorted({s["kind"] for s in json.loads(row["services"]) if s["kind"] in ("internet", "electricity")})


def replacement_terms(row):
    terms = {"internet": "internet at $69.99/month", "electricity": "electricity at $0.25/kWh"}
    return " and ".join(terms[s] for s in services(row))


def enrollment(row):
    if not row["city"]:
        return "Old service end orders confirmed. Text your new city to set up service."
    plans = replacement_terms(row)
    return (f"Old service end orders confirmed. For {plans} in {CITY} with $0 setup, "
            f"reply “Enroll Move #{row['plan_number']}” within 10 minutes.")

def queue_enrollment(db, row):
    if not row["city"] or not store.demo_auto_approve(db):
        return enrollment(row)
    db.execute("UPDATE move_orders SET status='enrollment_queued', expires=unixepoch()+600 WHERE id=?", (row["id"],))
    progress(db, row, "enrollment_queued", approval="demo")
    return f"Old service end orders confirmed. New service queued in {row['city']}."


def review(row):
    if row["requested_services"]:
        names = " and ".join(s["merchant"] for s in json.loads(row["services"]))
        return (f"I checked {row['scanned']} transactions. I can cancel {names} effective {row['effective']} "
                f"with $0 fees. Reply “Approve Move #{row['plan_number']}” or “Decline Move #{row['plan_number']}” within 10 minutes.")
    return (f"I checked all {row['scanned']} demo transactions. I can end the old "
            f"{' and '.join(services(row))} service effective {row['effective']} for $0 in cancellation fees. "
            "I’ll confirm the old services have ended before offering new enrollment. Gym, streaming and cloud stay in place. "
            f"Within 10 minutes, reply “Approve Move #{row['plan_number']}” or “Decline Move #{row['plan_number']}”.")


# City-only replies and enrollment decisions belong to the plan in this conversation.
ENROLL_BOTH = re.compile(
    r"(?:(?:please|yes[, ]*|go ahead and|can you|could you)\s+)*(?:set up|sign me up for|enroll me in|start|activate) "
    r"(?:both(?: (?:new |replacement )?services)?|(?:all |the |my )?(?:new|replacement) services|"
    r"(?:internet and electricity|electricity and internet))"
    r"(?: (?:at|for) (?:my |the )?new (?:place|home|address))?(?: in san jos[eé](?:,? california)?)?[.!?]*", re.I)


def followup(row, content):
    """Read-only local answers when the conversation model is unavailable."""
    words = content.lower()
    if re.search(r"\b(gym|membership|fitness|refund|cards?|laptop|transactions?)\b", words):
        return None
    items = json.loads(row["services"])
    ended = ", ".join(s["merchant"] for s in items if s["kind"] in ("internet","electricity"))
    kept = ", ".join(s["merchant"] for s in items if s["kind"] == "portable")
    result = f"The merchant confirmed end orders for {ended}, effective {row['effective']}, with $0 cancellation fees."
    if re.search(r"\b(undo|reverse|restore|reconnect|reactivate)\b", words):
        return "I can show the confirmed end orders. Restoring the old accounts requires contacting the merchants."
    if re.search(r"\b(keep|kept|remain|untouched|streaming|cloud)\b", words):
        return f"The move left {kept} in place." if kept else "The move only changed the listed home services."
    if re.search(r"\b(save|saving|saved|savings|cheaper)\b", words) and not re.search(r"save (me |us )?money", words):
        kind = "electricity" if re.search(r"\b(power|electricity|electric|energy)\b", words) else None
        if "internet" in words:
            kind = None if kind else "internet"
        if kind:
            cents = old_monthly_cost([s for s in items if s["kind"] == kind])
            if cents is not None:
                return f"${cents / 100:,.2f}/month in estimated old-home {kind} costs avoided. Based on the last bill."
        return cancellation_total(row) + "Net savings depend on the replacement bills."
    if re.search(r"\b(price|rate|cost)\b", words) and not re.search(r"\b(old|end|cancel|fee)\b", words):
        return f"The demo replacement rates for {CITY} are {replacement_terms(row)}, with $0 setup fees."
    if re.search(r"\b(new|replacement|enroll|next)\b", words):
        if row["status"] == "completed":
            return (f"The merchant also confirmed replacement {' and '.join(services(row))} in {row['city']}, "
                    f"effective {row['effective']}. The rates are " + replacement_terms(row) + ".")
        return result + " " + enrollment(row)
    if re.search(r"\b(cancel(?:led|ed|lation|lations)?|end(?:ed)?|confirm(?:ed|ation)?|proof|receipt|when|fee|which services)\b", words):
        return result
    return None


def new_order(db, binding, city, requested=None):
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    row = db.execute("""INSERT INTO move_orders(id,binding,status,city,effective,created_at,requested_services,plan_number)
        SELECT ?,?,'scanning',?,?,?,?,COALESCE(MAX(plan_number),0)+1 FROM move_orders RETURNING plan_number""",
        (uuid.uuid4().hex, binding, city, today, store.now(), json.dumps(requested) if requested else None)).fetchone()
    store.event(db, "move.requested", {})
    progress(db, row, "scanning")


def cancel_named(db, binding, targets):
    wanted = {kind for kind, pattern in (("internet", INTERNET), ("electricity", ELECTRICITY))
              if re.search(rf"\b{pattern}\b", targets, re.I)}
    replies = []
    for row in db.execute("""SELECT * FROM move_orders WHERE binding=? AND status NOT IN ('declined','no_services')
                             ORDER BY rowid DESC""", (binding,)):
        kinds = services(row)
        if row["status"] == "scanning":
            kinds = json.loads(row["requested_services"] or '["internet","electricity"]')
        covered = wanted.intersection(kinds)
        if not covered:
            continue
        label = " and ".join(sorted(covered))
        if row["status"] in ("old_cancelled", "enrollment_queued", "enrolling", "completed"):
            replies.append(f"The merchant already confirmed the old {label} end order for {row['effective']}.")
        elif row["status"] == "review":
            db.execute("UPDATE move_orders SET expires=unixepoch()+600 WHERE id=?", (row["id"],))
            replies.append(review(row))
        elif row["status"] == "paused":
            replies.append(f"The {label} end order needs merchant review. I’ll keep the existing order for verification.")
        else:
            replies.append(f"I’m already checking the {label} cancellation under plan #{row['plan_number']}.")
        wanted -= covered
    if wanted:
        kinds = sorted(wanted)
        new_order(db, binding, None, kinds)
        replies.append("I’ll check your bills and the cancellation terms for " + " and ".join(kinds) +
                       ", then verify the end order with the merchant.")
    return " ".join(replies)


def message(db, content, binding, intent=False, *, enrollment_intent=False, enrollment_request=None, enrollment_plan=None, local_reply=True):
    decision = DECIDE.fullmatch(content.strip())
    row = db.execute("SELECT * FROM move_orders WHERE binding=? ORDER BY rowid DESC LIMIT 1", (binding,)).fetchone()
    named = CANCEL_SERVICE.fullmatch(content.strip())
    if named:
        return cancel_named(db, binding, named["targets"])
    if intent and re.search(r"\b(?:cancel|disconnect|terminate|end|stop)\b", content, re.I) and re.search(rf"\b{SERVICE_NAME}\b", content, re.I):
        return ("Which services should I end? Reply “Cancel my internet”, “Cancel my electricity”, "
                "or “Cancel my internet and electricity” to choose the accounts.")
    if SWITCH_INTERNET.fullmatch(content.strip()):
        return ("I can compare internet plans or cancel your current demo internet service. "
                "A same-address plan switch is unavailable in this demo. To end service, reply “Cancel my internet”.")
    if decision:
        code = decision[2].lower()
        row = db.execute("""SELECT * FROM move_orders WHERE binding=? AND
                            ('#' || plan_number=? OR substr(id,1,8)=?)""", (binding, code, code)).fetchone()
        if not row or row["status"] not in ("review","old_cancelled"):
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
    if row and row["status"] in ("old_cancelled", "completed"):
        if city_only or ENROLL_BOTH.fullmatch(content.strip()):
            if row["status"] == "completed":
                return f"Your replacement services in {row['city']} are already confirmed for {row['effective']}."
            if city:
                db.execute("UPDATE move_orders SET city=? WHERE id=?", (CITY,row["id"]))
                row = db.execute("SELECT * FROM move_orders WHERE id=?", (row["id"],)).fetchone()
            db.execute("UPDATE move_orders SET expires=unixepoch()+600 WHERE id=?", (row["id"],))
            return queue_enrollment(db, row)
        if enrollment_intent:
            if row["status"] == "completed":
                return f"Your replacement services in {row['city']} are already confirmed for {row['effective']}."
            if enrollment_request and enrollment_request.explicit_order and enrollment_plan == row["plan_number"]:
                if enrollment_request.destination == "unsupported":
                    return f"The demo can set up replacement services in {CITY} only. Your old end orders are confirmed."
                if set(enrollment_request.services) != set(services(row)):
                    return f"This move supports the bundle of {' and '.join(services(row))}. Which services would you like to review?"
                destination = enrollment_request.destination
                if destination == "san_jose" or (destination == "existing_plan_city" and row["city"] == CITY):
                    db.execute("UPDATE move_orders SET city=?,expires=unixepoch()+600 WHERE id=?", (CITY,row["id"]))
                    row = db.execute("SELECT * FROM move_orders WHERE id=?", (row["id"],)).fetchone()
                    return queue_enrollment(db, row)
            if not row["city"]:
                return enrollment(row)
            return (f"The supported bundle for {row['city']} is {replacement_terms(row)}. "
                    "Reply “set up both services” to request that bundle.")
        # Let the grounded model answer free-form questions, even if it classified one as a move.
        if local_reply or intent:
            reply = followup(row, content)
            if reply or not intent:
                return reply
            return (f"Your move to {row['city']} is complete." if row["status"] == "completed"
                    else enrollment(row))
        return None
    if enrollment_intent and row and row["status"] in ("enrollment_queued", "enrolling"):
        return "Your replacement enrollment is already queued. I’ll send the merchant confirmation when it’s verified."
    if enrollment_intent:
        return "I need a confirmed old-service cancellation plan in this conversation before I can enroll replacement services."
    if not intent and not city_only and not (row and row["status"] == "needs_city" and city):
        return None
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
    new_order(db, binding, CITY if city else None)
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
            if row["requested_services"]:
                requested = json.loads(row["requested_services"])
                found = [service for service in found if service["kind"] in requested]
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
                text = f"I reviewed {len(rows)} transactions and queued cancellation of {' and '.join(services(updated))} with $0 fees."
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
            if row["requested_services"]:
                names = " and ".join(s["merchant"] for s in json.loads(row["services"]))
                notify(db, row, f"{names} confirmed cancellation effective {row['effective']}, with $0 fees. " + cancellation_total(row).strip())
            else:
                notify(db,row,cancellation_total(row) + queue_enrollment(db, row))
            return
        notify(db,row, cancellation_total(row) + f"New service confirmed for {CITY}. Replacement bills determine net savings." if confirmed else
               "I paused the move because the independent merchant record did not confirm all service changes.")


def tick():
    import fcntl
    with open(str(store.path()) + ".move.lock", "a") as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        tick_locked()
