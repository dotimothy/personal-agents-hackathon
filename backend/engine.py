"""Durable workflow for a single controlled merchant and one local demo user."""
import fcntl
import json
from datetime import UTC, datetime, timedelta

from backend import store
from backend.models.contracts import GymTerms, Membership


class Conflict(Exception):
    pass


def decide(db, revision, approve):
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
        store.message(db, "assistant", "You approved the Demo Fitness cancellation. I’ll check the terms again before submitting it.")
    else:
        store.transition(db, "rejected", "mission.rejected")
        store.message(db, "assistant", "You declined the cancellation. Your demo membership will stay as it is.")
    return store.mission(db)


def pause(db, explanation):
    store.transition(db, "paused", "mission.paused", explanation)
    store.message(db, "assistant", explanation)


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
        store.message(db, "assistant", f"Demo Fitness lists a ${member.monthly_price_cents/100:.2f} monthly membership. "
                      f"Cancellation takes effect {member.effective_date} with a $0 fee. Review the mission to approve or decline.")


def submit(adapter):
    member = read(adapter)
    with store.database(write=True) as db:
        row = store.current(db)
        approval = db.execute("SELECT * FROM approvals WHERE id=?", (row["approval_id"],)).fetchone()
        valid = (approval and approval["user_id"] == store.USER and approval["account"] == store.ACCOUNT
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
        store.transition(db, "executing", "browser.started")
    try:
        adapter.cancel_membership(expected_terms=expected)
    except Exception:
        with store.database(write=True) as db:
            store.event(db, "browser.uncertain", {"action": "cancel_subscription"})
    with store.database(write=True) as db:
        store.transition(db, "verifying", "mission.verifying")


def verify(adapter):
    member = read(adapter)
    with store.database(write=True) as db:
        row = store.current(db)
        evidence_id = observe(db, member)
        if member.status != "cancelled" or not member.confirmation_reference or terms(member) != json.loads(row["terms"]):
            pause(db, "The independent membership check did not confirm the authorized cancellation. No savings were recorded.")
            return
        db.execute("INSERT INTO financial_results VALUES(?,?,?,?)",
                   (store.MISSION, "annual_savings", member.monthly_price_cents * 12, evidence_id))
        store.event(db, "subscription.cancelled", {"evidence_id": evidence_id})
        store.transition(db, "completed", "mission.completed")
        store.message(db, "assistant", f"Demo Fitness confirms cancellation effective {member.effective_date}. "
                      f"Your estimated annual savings are ${member.monthly_price_cents * 12/100:.2f}.")


def tick(adapter):
    # The OS releases this per-database lock on process death. A second server
    # can serve reads while only one worker owns this merchant's browser.
    with open(str(store.path()) + ".worker.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        with store.database() as db:
            status = store.current(db)["status"]
        try:
            if status in {"discovered", "researching"}:
                research(adapter)
            elif status == "queued":
                submit(adapter)
            elif status in {"executing", "verifying"}:
                verify(adapter)
        except Exception:
            with store.database(write=True) as db:
                pause(db, "The local merchant check was interrupted. Review the membership before continuing.")
