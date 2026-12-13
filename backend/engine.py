"""Durable workflow for a single controlled merchant and one local demo user."""
import fcntl
import json
import time
from datetime import UTC, datetime, timedelta

from backend import board_log, browser_activity, gym_browser, store
from backend.models.contracts import GymTerms, Membership


class Conflict(Exception):
    pass


def decide(db, revision, approve, *, standing=False, demo=False):
    row = store.current(db)
    if row["revision"] != revision or row["status"] != "awaiting_approval":
        raise Conflict("The mission has changed. Review the current terms.")
    if approve:
        expiry = (datetime.now(UTC) + timedelta(minutes=10)).isoformat()
        approval = db.execute(
            """INSERT INTO approvals(mission_id,user_id,account,action,terms,revision,expires_at)
               VALUES(?,?,?,?,?,?,?)""",
            (store.MISSION, store.USER, store.ACCOUNT, "cancel_subscription", row["terms"], revision, expiry),
        ).lastrowid
        db.execute("UPDATE mission SET approval_id=? WHERE id=?", (approval, store.MISSION))
        store.transition(db, "queued", "mission.approved")
        if demo:
            store.event(db, "demo.approved", {"action": "gym_cancel", "revision": revision})
            store.message(db, "assistant", "Demo auto-approval covered the gym cancellation. I’ll recheck the merchant terms before submitting.")
        elif standing:
            store.message(db, "assistant", "Your standing permission covers the unused Demo Fitness membership. I’ll confirm its terms before submitting.")
        else:
            store.message(db, "assistant", "You approved the Demo Fitness cancellation. I’ll check the terms again before submitting it.")
    else:
        store.transition(db, "rejected", "mission.rejected")
        store.message(db, "assistant", "You declined the cancellation. Your demo membership will stay as it is.")
    return store.mission(db)


def pause(db, explanation):
    store.transition(db, "paused", "mission.paused", explanation)
    mid = store.message(db, "assistant", explanation)
    board_log.whatsapp_update(db, "gym", 1, f"paused-{store.current(db)['revision']}", explanation, message_id=mid)


def read(adapter):
    return Membership.model_validate(adapter.read_membership())


def terms(membership):
    return {key: getattr(membership, key) for key in GymTerms.model_fields}


def observe(db, member):
    return store.evidence(db, "Demo Fitness Membership Page",
                          f"Membership {member.status}. Monthly price ${member.monthly_price_cents/100:.2f}. "
                          f"Cancellation fee ${member.fee_cents/100:.2f}. Effective {member.effective_date}.",
                          member.confirmation_reference)


def research(adapter):
    with store.database(write=True) as db:
        if store.current(db)["status"] == "discovered":
            store.transition(db, "researching", "mission.researching")
    member = read(adapter)
    with store.database(write=True) as db:
        observe(db, member)
        if member.status != "active" or member.fee_cents != 0:
            pause(db, "The membership is inactive or has a cancellation fee. Review the merchant terms.")
            return
        db.execute("UPDATE mission SET terms=?,approval_id=NULL WHERE id=?", (json.dumps(terms(member)), store.MISSION))
        store.transition(db, "awaiting_approval", "mission.awaiting_approval")
        if store.demo_auto_approve(db):
            return
        store.message(db, "assistant", f"Demo Fitness lists a ${member.monthly_price_cents/100:.2f} monthly membership. "
                      f"Cancellation takes effect {member.effective_date} with a $0 fee. Review the mission to approve or decline.")


def submit(adapter):
    member = read(adapter)
    with store.database(write=True) as db:
        row = store.current(db)
        approval = db.execute("SELECT * FROM approvals WHERE id=?", (row["approval_id"],)).fetchone()
        # A concurrent revocation may have returned the mission to manual review
        # while the independent read was in flight.
        if row["status"] != "queued":
            return
        from backend import auto_mode
        valid = (approval and auto_mode.can_submit(db, approval) and approval["user_id"] == store.USER and approval["account"] == store.ACCOUNT
                 and approval["action"] == "cancel_subscription" and approval["mission_id"] == store.MISSION
                 and approval["revision"] + 1 == row["revision"]
                 and datetime.fromisoformat(approval["expires_at"]) > datetime.now(UTC))
        observe(db, member)
        if not valid or member.status != "active" or json.loads(approval["terms"]) != terms(member):
            pause(db, "The approval expired or the membership terms changed. Request a new review before cancelling.")
            return
        expected = terms(member)
        # Commit intent before the first possible merchant write. Recovery only reads.
        db.execute("UPDATE mission SET attempt_count=attempt_count+1 WHERE id=?", (store.MISSION,))
        browser_activity.begin(db)
        store.transition(db, "executing", "browser.started")
    try:
        if adapter is gym_browser:
            with browser_activity.order("gym", 1, "Demo Fitness"):
                adapter.cancel_membership(expected_terms=expected, on_page=browser_activity.capture)
        else:
            adapter.cancel_membership(expected_terms=expected)
    except Exception:
        with store.database(write=True) as db:
            store.event(db, "browser.uncertain", {"action": "cancel_subscription"})
    with store.database(write=True) as db:
        store.transition(db, "verifying", "mission.verifying")


def verify(adapter):
    from backend.integrations import scan_tracing
    with scan_tracing.measure("gym.verify_membership") as check:
        member = read(adapter)
    with store.database(write=True) as db:
        row = store.current(db)
        evidence_id = observe(db, member)
        board_log.operation(db, "gym", 1, "Notte", "Verify Membership",
                            f"Read /gym in a fresh session. Merchant status: {member.status}.",
                            "Independent Chromium" if adapter is gym_browser else "Local Adapter", check.ms, traced=check.traced)
        if member.status != "cancelled" or not member.confirmation_reference or terms(member) != json.loads(row["terms"]):
            pause(db, "The independent membership check did not confirm the authorized cancellation. No savings were recorded.")
            return
        db.execute("INSERT INTO financial_results VALUES(?,?,?,?)",
                   (store.MISSION, "annual_savings", member.monthly_price_cents * 12, evidence_id))
        store.event(db, "subscription.cancelled", {"evidence_id": evidence_id})
        store.transition(db, "completed", "mission.completed")
        text = (f"Demo Fitness confirms cancellation effective {member.effective_date}. "
                f"Your estimated annual savings are ${member.monthly_price_cents * 12/100:.2f}.")
        mid = store.message(db, "assistant", text)
        board_log.whatsapp_update(db, "gym", 1, "verified", text, message_id=mid)


def tick(adapter):
    # The OS releases this per-database lock on process death. A second server
    # can serve reads while only one worker owns this merchant's browser.
    with open(str(store.path()) + ".worker.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        actions = {
            "discovered": (research, "awaiting_approval"),
            "researching": (research, "awaiting_approval"),
            "queued": (submit, "verifying"),
            "executing": (verify, "completed"),
            "verifying": (verify, "completed"),
        }
        with store.database(write=True) as db:
            row = store.current(db)
            if row["status"] == "awaiting_approval" and store.demo_auto_approve(db):
                requested = db.execute("""SELECT 1 FROM events WHERE user_id=? AND
                    type IN ('savings.requested','gym.cancellation_requested') LIMIT 1""", (store.USER,)).fetchone()
                if requested:
                    decide(db, row["revision"], True, demo=True)
                return
        if row["status"] not in actions:
            return
        action, expected = actions[row["status"]]
        started = time.monotonic()
        attempt = row["attempt_count"] + int(row["status"] == "queued")
        with store.database(write=True) as db:
            # With the OS lock held, unfinished spans belong to a crashed worker.
            db.execute("UPDATE traces SET outcome='interrupted' WHERE outcome='running'")
            span = db.execute(
                """INSERT INTO traces(mission_id,attempt,action,provider,workflow_version,
                        started_at,expected_state,outcome) VALUES(?,?,?,?,?,?,?,?)""",
                (store.MISSION, attempt, action.__name__, "playwright", "gym-v1",
                 store.now(), expected, "running"),
            ).lastrowid
        try:
            action(adapter)
        except Exception:
            with store.database(write=True) as db:
                pause(db, "The local merchant check was interrupted. Review the membership before continuing.")
        elapsed_ms = round((time.monotonic() - started) * 1000)
        with store.database(write=True) as db:
            observed = store.current(db)["status"]
            db.execute(
                "UPDATE traces SET observed_state=?,latency_ms=?,outcome=? WHERE id=?",
                (observed, elapsed_ms, "success" if observed == expected else "paused", span),
            )
