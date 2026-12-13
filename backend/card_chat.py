"""Local conversation adapter for a planned purchase and an existing wallet."""

import re
from decimal import Decimal

CARD = re.compile(r"\bcards?\b", re.I)
REQUEST = re.compile(r"\b(which|what|best|use|choose|compare|recommend|recommendation)\b", re.I)
OTHER_TASK = re.compile(r"\b(cancel|refund|recover|recovered|saved|save me money|switch|rescan|never\s*mind|stop)\b", re.I)
CATEGORIES = {
    "electronics": r"electronics|laptops?|computers?|tablets?|smartphones?",
    "groceries": r"groceries|grocery|supermarkets?",
    "dining": r"dining|restaurants?",
    "travel": r"travel|airfare|flights?|hotels?",
    "gas": r"gas|gasoline|fuel",
    "other": r"other category|category other|^other(?=[.!]?$)",
}
NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?"
USD = re.compile(rf"(?:\$\s*({NUMBER})|\bUSD\s+({NUMBER})|\b({NUMBER})\s*(?:USD|dollars?)\b)(?![\d,.]\d|\d)", re.I)
AMOUNT_ONLY = re.compile(rf"\s*({NUMBER})\s*[.!]?\s*")
FOREIGN = re.compile(r"[€£¥₹]|\b(?:EUR|GBP|CAD|AUD|NZD|JPY|INR|euros?|pounds?|yen)\b|\b(?:CA|C|AU|A|NZ)\$", re.I)
MAX_CENTS = 100_000_000


def extract_amount(text):
    """Return cents and whether the sender attempted to provide an amount."""
    if FOREIGN.search(text) or re.search(r"[-−]\s*(?:\$|\d)|\$\s*[-−]", text):
        return None, True
    matches = list(USD.finditer(text))
    if len(matches) > 1:
        return None, True
    if matches:
        match = matches[0]
        remainder = text[:match.start()] + " " + text[match.end():]
        if re.search(r"[0-9$]|\b(?:thousand|million|hundred)\b", remainder, re.I):
            return None, True
        if match.end() < len(text) and text[match.end()].isalnum():
            return None, True
        number = next(value for value in match.groups() if value)
    else:
        bare = AMOUNT_ONLY.fullmatch(text)
        if not bare:
            return None, bool(re.search(r"\$|\b(?:USD|dollars?)\b", text, re.I))
        number = bare.group(1)
    number = number.replace(",", "")
    if len(number) > 12:
        return None, True
    cents = int(Decimal(number) * 100)
    return (cents if 0 < cents <= MAX_CENTS else None), True


def money(cents):
    amount = abs(cents)
    sign = "-" if cents < 0 else ""
    return f"{sign}${amount // 100:,}.{amount % 100:02d}"


def format_quote(quote, amount, *, compact=False):
    cards = quote["ranked_cards"]
    by_id = {card["card_id"]: card for card in cards}
    best = by_id.get(quote["best_card_id"])
    default = by_id.get(quote["default_card_id"])
    if best is None:
        return "I couldn’t rank the cards with the available terms. Check your wallet in My Cards."
    if compact:
        text = (f"I’d use {best['alias']} for the {money(amount)} purchase. "
                f"Estimated net rewards: {money(best['net_reward_cents'])}.")
        rates = best.get("rate_breakdown")
        if rates and rates["category_spend_cents"] == amount and quote.get("category"):
            text += f" It earns {rates['category_rate_bps'] / 100:g}% on {quote['category']}."
        if default and default != best and quote["incremental_reward_cents"] is not None:
            text += f" That’s {money(quote['incremental_reward_cents'])} more than {default['alias']}, your default."
        if quote.get("conditional"):
            text += " Some terms still need confirmation. The assumptions are in My Cards."
        if best["net_reward_cents"] < 0:
            text = (f"Even the best option, {best['alias']}, would cost about "
                    f"{money(-best['net_reward_cents'])} more than it earns. Check the terms in My Cards.")
        return text
    lines = [f"I’d use {best['alias']} for this {money(amount)} planned purchase. It has the best estimated return under the fictional demo terms."]
    for rank, card in enumerate(cards, start=1):
        lines.append(f"{rank}. {card['alias']} — {money(card['gross_reward_cents'])} gross, "
                     f"{money(card['fees_cents'])} in fees, {money(card['net_reward_cents'])} net.")
    if default and quote["incremental_reward_cents"] is not None:
        lines.append(f"That’s an estimated {money(quote['incremental_reward_cents'])} more than using your default card, {default['alias']}.")
    if quote.get("conditional"):
        lines.append("This ranking depends on confirmation of the listed assumptions.")
    if best["net_reward_cents"] < 0:
        lines.append("Expected costs exceed rewards even on the highest-ranked card.")
    assumptions = dict.fromkeys(item for card in cards for item in card["assumptions"])
    if assumptions:
        lines.append("Assumptions include " + " ".join(assumptions))
    lines.append("This estimate covers a planned purchase. Earned rewards are recorded separately after posting.")
    return "\n".join(lines)


def reply(db, user_id, content, *, recommend_fn=None, compact=False):
    """Consume a card question or its follow-up within the caller's transaction."""
    db.execute("""CREATE TABLE IF NOT EXISTS pending_card_intents (
        user_id TEXT PRIMARY KEY, amount_cents INTEGER, category TEXT, updated_at INTEGER NOT NULL
    )""")
    db.execute("DELETE FROM pending_card_intents WHERE updated_at < unixepoch() - 1800")
    pending = db.execute("SELECT amount_cents, category FROM pending_card_intents WHERE user_id=?", (user_id,)).fetchone()
    request = bool(CARD.search(content) and REQUEST.search(content))
    if not request and not pending:
        return None

    amount, supplied_amount = extract_amount(content)
    categories = [key for key, pattern in CATEGORIES.items() if re.search(rf"\b(?:{pattern})\b", content, re.I)]
    if OTHER_TASK.search(content) or (not request and not supplied_amount and not categories):
        db.execute("DELETE FROM pending_card_intents WHERE user_id=?", (user_id,))
        return None
    # Each new, explicit question starts a separate purchase.
    if pending and not request and not supplied_amount:
        amount = pending[0]
    category = categories[0] if len(categories) == 1 else None
    if pending and not request and not categories:
        category = pending[1]

    if amount is None or category is None:
        db.execute("""INSERT INTO pending_card_intents VALUES (?, ?, ?, unixepoch())
            ON CONFLICT(user_id) DO UPDATE SET amount_cents=excluded.amount_cents,
            category=excluded.category, updated_at=excluded.updated_at""", (user_id, amount, category))
        questions = []
        if amount is None:
            questions.append("What’s the purchase amount in US dollars?")
        if category is None:
            questions.append("Which purchase category applies? Choose electronics, groceries, dining, travel, gas, or other.")
        return " ".join(questions)

    db.execute("DELETE FROM pending_card_intents WHERE user_id=?", (user_id,))
    if recommend_fn is None:
        from backend.card_quotes import recommend as recommend_fn
    try:
        quote = recommend_fn(db, user_id, {"amount_cents": amount, "currency": "USD", "category": category})
    except ValueError as error:
        return str(error)
    return format_quote(quote, amount, compact=compact)
