"""Import a matching posted reward from the controlled issuer fixture."""
import json

from .card_registry import fixture


def totals(db, user_id):
    row = db.execute("""SELECT COALESCE(SUM(total_reward_cents),0),COALESCE(SUM(incremental_reward_cents),0)
                        FROM reward_postings WHERE user_id=?""", (user_id,)).fetchone()
    return {"rewards_earned_cents": row[0], "additional_rewards_earned_cents": row[1]}


def verify_posting(db, user_id, quote_id, posting_id):
    issuer = next((p for p in fixture("demo_wallet.json")["controlled_issuer_postings"]
                   if p["posting_id"] == posting_id and p["user_id"] == user_id and p["status"] == "posted"), None)
    row = db.execute("SELECT quote_json FROM reward_quotes WHERE id=? AND user_id=?", (quote_id, user_id)).fetchone()
    if not issuer or not row:
        raise ValueError("No matching quote and independently posted demo issuer record.")
    quote = json.loads(row[0])
    matches = (issuer["purchase_amount_cents"] == quote["amount_cents"] and issuer["currency"] == quote["currency"]
               and issuer["merchant"] == quote["merchant"] and issuer["category"] == quote["category"]
               and issuer["card_id"] == quote["best_card_id"] and not quote["conditional"])
    if not matches:
        raise ValueError("The issuer posting does not match this quoted purchase.")
    default = next(item for item in quote["ranked_cards"] if item["card_id"] == quote["default_card_id"])
    gross = issuer["posted_reward_cents"]
    extra = max(0, gross - default["gross_reward_cents"]) if issuer["card_id"] != quote["default_card_id"] else 0
    created = db.execute("INSERT OR IGNORE INTO reward_postings VALUES(?,?,?,?,?,?)",
                         (posting_id, user_id, quote_id, gross, extra, issuer["posted_at"])).rowcount
    return {"posting_id": posting_id, "created": bool(created), **totals(db, user_id)}
