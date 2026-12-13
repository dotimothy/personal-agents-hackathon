"""Link active demo workflows to the transaction records they actually use."""

import json

from backend import discovery, store
from backend.integrations import local_mail


GYM_STAGES = {
    "discovered": ("Checking Membership", "working"),
    "researching": ("Checking Membership", "working"),
    "awaiting_approval": ("Awaiting Cancellation Approval", "waiting"),
    "queued": ("Cancellation Queued", "working"),
    "executing": ("Cancelling Membership", "working"),
    "verifying": ("Verifying Cancellation", "working"),
}
MOVE_STAGES = {
    "review": ("Awaiting Move Approval", "waiting"),
    "queued": ("Service Changes Queued", "working"),
    "executing": ("Ending Old Service", "working"),
    "enrollment_queued": ("Enrollment Queued", "working"),
    "enrolling": ("Checking New Service", "working"),
}


def snapshot(db, savings_run, move_plan):
    items = []

    def add(source_id, label, state):
        if source_id:
            items.append(dict(source_id=source_id, label=label, state=state))

    gym_stage = GYM_STAGES.get(store.current(db)["status"])
    if gym_stage:
        latest_charge = db.execute("""SELECT t.source_id
            FROM evidence e JOIN transactions t ON t.source_id=e.confirmation_reference
            WHERE e.mission_id=? AND e.source='Synthetic Checking Ledger' AND t.user_id=?
            ORDER BY t.posted_on DESC, t.source_id DESC LIMIT 1""", (store.MISSION, store.USER)).fetchone()
        if latest_charge:
            add(latest_charge[0], *gym_stage)

    overview = None
    if savings_run and not savings_run["finished_at"]:
        ledger = next((step for step in savings_run["steps"] if step["sponsor"] == "smol Machines"), None)
        overview = ("Savings Scan Queued" if ledger is None else
                    "Ledger Scan Awaiting Retry" if ledger["status"] == "retry" else "Scanning Transactions")
        notte = next((step for step in savings_run["steps"] if step["sponsor"] == "Notte"), None)
        if (not ledger or ledger["status"] != "running") and notte and notte["status"] in {"running", "retry"}:
            retry = notte["status"] == "retry"
            overview = "Offer Check Awaiting Retry" if retry else "Comparing Internet Offers"
            targets = db.execute("""SELECT json_extract(payload, '$.transaction_ids')
                FROM events WHERE user_id=? AND type='savings.progress'
                  AND json_extract(payload, '$.run_id')=? AND json_extract(payload, '$.sponsor')='Notte'
                  AND json_type(payload, '$.transaction_ids')='array'
                ORDER BY event_id DESC LIMIT 1""", (store.USER, savings_run["id"])).fetchone()
            if targets:
                for source_id in json.loads(targets[0]):
                    add(source_id, overview, "waiting" if retry else "working")

    if move_plan:
        if move_plan["status"] == "scanning" and overview is None:
            overview = "Checking Bills For Your Move"
        move_stage = MOVE_STAGES.get(move_plan["status"])
        if move_stage:
            for service in move_plan["services"]:
                if service["kind"] in {"internet", "electricity"}:
                    day = service["last_posted_on"]
                    source_id = discovery.billed_transaction(
                        db, store.USER, service["account"], service["merchant"], service["last_amount_cents"],
                        as_of=day, posted_on=day,
                    )
                    add(source_id, *move_stage)

    refund = db.execute("""SELECT status FROM local_mail_cases WHERE user_id=? AND id=?
                        AND status IN ('awaiting_merchant','merchant_promised')""",
                        (store.USER, local_mail.CASE_ID)).fetchone()
    if refund:
        receipt_charge = db.execute("""SELECT source_id FROM transactions
            WHERE user_id=? AND source_id='demo_laptop_dec' AND merchant=? AND amount_cents=? AND currency='USD'""",
            (store.USER, local_mail.MERCHANT, local_mail.PURCHASE_CENTS)).fetchone()
        if receipt_charge:
            label = "Awaiting Merchant Reply" if refund["status"] == "awaiting_merchant" else "Refund Pending"
            add(receipt_charge[0], label, "waiting")

    return dict(overview=overview, items=items)
