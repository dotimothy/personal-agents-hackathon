"""Read-only savings totals grounded in posted and verified records."""
import json

from backend import card_chat, store


def savings_summary(db, binding):
    dashboard = store.dashboard(db)
    annual = dashboard["estimated_annual_savings_cents"]
    cash = dashboard["verified_recovery_cents"]
    money = card_chat.money
    refund = f"{money(cash)} cash recovered" + (" from the John Summit refund" if cash else "")
    summary = (f"{money(annual + cash)} combining {refund} and {money(annual)} projected over one year "
               "from verified gym savings.")
    old_bills = {}
    for row in db.execute("""SELECT services FROM move_orders m WHERE binding=? AND EXISTS (
        SELECT 1 FROM events WHERE type='move.updated' AND json_extract(payload,'$.plan_number')=m.plan_number
        AND json_extract(payload,'$.state')='old_cancelled') ORDER BY plan_number""", (binding,)):
        for bill in json.loads(row["services"]):
            if (bill["kind"] in ("internet", "electricity") and bill.get("account")
                    and type(bill.get("last_amount_cents")) is int):
                old_bills[(bill["account"],bill["merchant"])] = bill["last_amount_cents"]
    if old_bills:
        bills = f"{money(sum(old_bills.values()))}/month in old service bills avoided before replacement costs."
        return (summary + " Separately, " + bills) if annual or cash else bills + " " + summary
    return summary
