import json
import uuid
from datetime import UTC, datetime

from .card_registry import cards, timestamp
from .merchant_classifier import classify
from .reward_calculator import calculate


def preview(db, user_id, values):
    allowed = {"amount_cents", "currency", "merchant", "category", "default_card_id"}
    if not isinstance(values, dict) or set(values) - allowed:
        raise ValueError("Enter a purchase amount, currency and merchant or category.")
    amount = values.get("amount_cents")
    if type(amount) is not int or not 0 < amount <= 999_999_999_99:
        raise ValueError("Enter a positive purchase amount in cents, up to $999,999,999.99.")
    if values.get("currency") != "USD":
        raise ValueError("The demo wallet supports USD estimates.")
    for field in ("category", "merchant", "default_card_id"):
        value = values.get(field)
        if value is not None and (not isinstance(value, str) or len(value) > 100 or not value.isprintable()):
            raise ValueError(f"Invalid {field}.")
    wallet = cards(db, user_id)
    if not wallet:
        raise ValueError("Add an existing card to My Cards before requesting a quote.")
    default_id = values.get("default_card_id") or next(c["id"] for c in wallet if c["is_default"])
    if default_id not in {c["id"] for c in wallet}:
        raise ValueError("The comparison card is missing from your wallet.")
    merchant = (values.get("merchant") or "").strip() or None
    category = classify(merchant, values.get("category"))
    ranked = []
    excluded = []
    today = datetime.now(UTC).date()
    for card in wallet:
        if card["currency"] != values["currency"]:
            excluded.append({"card_id": card["id"], "reason": "Currency mismatch."})
            continue
        try:
            ranked.append(calculate(card, amount, category, today))
        except ValueError as exc:
            excluded.append({"card_id": card["id"], "reason": str(exc)})
    if not ranked:
        raise ValueError("No card has usable reward terms for this purchase.")
    ranked.sort(key=lambda row: (-row["net_reward_cents"], row["card_id"] != default_id, row["card_id"]))
    best = ranked[0]
    default = next((row for row in ranked if row["card_id"] == default_id), None)
    if not default:
        raise ValueError("Choose a comparison card with current reward terms.")
    assumptions = ["Rates are fictional and this purchase is planned. No rewards have posted."]
    if best["net_reward_cents"] < 0:
        assumptions.append("Every eligible card has estimated costs above its reward.")
    quote = dict(id=f"quote_{uuid.uuid4().hex}", amount_cents=amount, currency="USD", category=category,
                 merchant=merchant, best_card_id=best["card_id"], default_card_id=default_id,
                 incremental_reward_cents=best["net_reward_cents"]-default["net_reward_cents"],
                 ranked_cards=ranked, excluded_cards=excluded, simulation=True,
                 conditional=bool(excluded) or any(row["conditional"] for row in ranked), assumptions=assumptions,
                 rules_version=best["rules_version"], as_of=best["as_of"], created_at=timestamp())
    return quote


def recommend(db, user_id, values):
    quote = preview(db, user_id, values)
    db.execute("INSERT INTO reward_quotes VALUES(?,?,?)", (quote["id"], user_id, json.dumps(quote)))
    return quote


def history(db, user_id):
    return [json.loads(row[0]) for row in db.execute(
        "SELECT quote_json FROM reward_quotes WHERE user_id=? ORDER BY rowid DESC", (user_id,))]
