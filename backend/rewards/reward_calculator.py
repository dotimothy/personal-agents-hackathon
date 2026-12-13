"""One fixed cash-back estimate, rounded once after applying eligible spend."""
from datetime import date

from backend.models.contracts import CashBackBreakdown


def _known_int(value):
    return type(value) is int and value >= 0


def calculate(card, amount_cents, category, today: date):
    assumptions = []
    conditional = False
    base = card.get("base_rate_bps")
    if not _known_int(base):
        raise ValueError("A base cash-back rate is missing.")
    rates = card.get("category_rates_bps", {})
    bonus = rates.get(category, base)
    if not _known_int(bonus):
        raise ValueError("A category rate is missing.")
    if rates and not category:
        assumptions.append("Category unknown. Only the base rate is included.")
        conditional = True
    day = today.isoformat()
    if (card.get("effective_from") and day < card["effective_from"]
            or card.get("effective_until") and day > card["effective_until"]):
        raise ValueError("The configured reward terms are outside their effective dates.")
    if not card.get("as_of") or card["as_of"] > day:
        raise ValueError("A dated reward source is required.")
    # Explicit expiry of the category promotion only removes the bonus component.
    if bonus != base and (
        card.get("activation") != "active"
        or card.get("bonus_effective_until") and day > card["bonus_effective_until"]
        or card.get("bonus_effective_from") and day < card["bonus_effective_from"]
    ):
        conditional |= card.get("activation") not in ("active", "inactive")
        assumptions.append("The category bonus is inactive, outside its dates, or unconfirmed.")
        bonus = base
    eligible = amount_cents
    if bonus != base:
        if "bonus_cap_cents" not in card:
            eligible = 0
            conditional = True
            assumptions.append("The category cap is unknown. Only the base rate is included.")
        elif card["bonus_cap_cents"] is not None:
            cap = card["bonus_cap_cents"]
            remaining = card.get("remaining_allowance_cents")
            if not _known_int(cap) or not _known_int(remaining):
                eligible = 0
                conditional = True
                assumptions.append("Remaining bonus allowance is unknown. Only the base rate is included.")
            else:
                eligible = min(amount_cents, remaining, cap)
                assumptions.append(f"The category rate applies to {eligible} cents of this purchase.")
    # Basis points are ten-thousandths. All inputs are nonnegative so adding
    # half the divisor before integer division implements round-half-up.
    gross = (eligible * bonus + (amount_cents - eligible) * base + 5000) // 10000
    fee = card.get("fee_cents")
    interest = card.get("interest_cents")
    for value, label in [(fee, "fee"), (interest, "interest")]:
        if value is None:
            conditional = True
            assumptions.append(f"Incremental {label} is unknown and excluded from this estimate.")
        elif not _known_int(value):
            raise ValueError(f"Invalid incremental {label}.")
    net = gross - (fee or 0) - (interest or 0)
    if net < 0:
        assumptions.append("Expected fees and interest exceed the reward.")
    if not assumptions:
        assumptions.append("Uses the configured fictional cash-back rate, fees and interest.")
    return dict(card_id=card["id"], alias=card["alias"], gross_reward_cents=gross,
                rate_breakdown=CashBackBreakdown(base_rate_bps=base, category_rate_bps=bonus,
                                                 category_spend_cents=eligible if bonus != base else 0).model_dump(),
                fees_cents=fee or 0, interest_cents=interest or 0, net_reward_cents=net,
                conditional=conditional, assumptions=assumptions,
                rules_version=card["rules_version"], as_of=card["as_of"])
