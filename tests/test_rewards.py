import sqlite3
from datetime import date

import pytest

from backend import rewards
from backend.rewards.reward_calculator import calculate

USER = "demo_user"
PURCHASE = dict(amount_cents=149900, currency="USD", merchant="Demo Electronics")
DAY = date(2026, 12, 13)


@pytest.fixture
def db():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    rewards.initialize(db, USER)
    yield db
    db.close()


def test_laptop_and_history(db):
    quote = rewards.recommend(db, USER, PURCHASE)
    assert quote["simulation"] and not quote["conditional"]
    assert quote["best_card_id"] == "card_a"
    assert quote["default_card_id"] == "card_d"
    assert quote["incremental_reward_cents"] == 5246
    assert quote["category"] == "electronics"
    assert [r["gross_reward_cents"] for r in quote["ranked_cards"]] == [7495, 4497, 2998, 2249]
    assert rewards.history(db, USER) == [quote]
    assert rewards.totals(db, USER) == {"rewards_earned_cents": 0, "additional_rewards_earned_cents": 0}


def test_wallet_and_quote_ownership(db):
    rewards.initialize(db, "other")
    new = rewards.add_card(db, USER, dict(product_id="product_a", alias="My Points", is_default=True))
    with pytest.raises(ValueError):
        rewards.update_card(db, "other", new["id"], {"alias": "Edit"})
    quote = rewards.recommend(db, USER, PURCHASE)
    assert quote["best_card_id"] == quote["default_card_id"] == new["id"]
    assert quote["incremental_reward_cents"] == 0
    assert rewards.history(db, "other") == []
    rewards.update_card(db, USER, new["id"], {"alias": "Green"})
    assert quote == rewards.history(db, USER)[0]
    assert rewards.cards(db, USER)[-1]["alias"] == "Green"
    rewards.delete_card(db, USER, new["id"])
    assert [c["id"] for c in rewards.cards(db, USER) if c["is_default"]] == ["card_a"]
    for card in rewards.cards(db, USER):
        rewards.delete_card(db, USER, card["id"])
    rewards.initialize(db, USER)
    assert rewards.cards(db, USER) == []
    with pytest.raises(ValueError):
        rewards.recommend(db, USER, PURCHASE)
    assert rewards.add_card(db, USER, {"product_id": "product_c"})["is_default"]


def test_inputs_and_unknown_purchase(db):
    for fields in [{"amount_cents": 0}, {"amount_cents": True}, {"amount_cents": 1.5},
                   {"currency": "EUR"}, {"default_card_id": "not_mine"}, {"card_number": "unneeded"}]:
        with pytest.raises(ValueError):
            rewards.recommend(db, USER, dict(PURCHASE, **fields))
    with pytest.raises(ValueError):
        rewards.add_card(db, USER, {"product_id": "product_a", "cvv": "123"})
    quote = rewards.recommend(db, USER, dict(PURCHASE, merchant="Independent Store"))
    assert quote["category"] is None
    assert quote["conditional"] and quote["best_card_id"] == "card_d"


@pytest.mark.parametrize(("category", "winner", "cashback"), [
    ("electronics", "card_a", 500), ("gas", "card_a", 300), ("groceries", "card_b", 500),
    ("dining", "card_c", 400), ("travel", "card_c", 400), ("other", "card_d", 150),
])
def test_category_recommendations(db, category, winner, cashback):
    quote = rewards.recommend(db, USER, dict(PURCHASE, amount_cents=10000, category=category))
    assert quote["best_card_id"] == winner
    first = quote["ranked_cards"][0]
    assert first["net_reward_cents"] == cashback
    assert first["rate_breakdown"]["category_spend_cents"] == (0 if category == "other" else 10000)
    assert rewards.history(db, USER)[0] == quote


@pytest.fixture
def rule(db):
    return dict(rewards.cards(db, USER)[0], base_rate_bps=100,
                category_rates_bps={"electronics": 500}, bonus_cap_cents=5000,
                remaining_allowance_cents=4000)


def test_category_cap_and_uncertainty(rule):
    assert calculate(rule, 10000, "electronics", DAY)["gross_reward_cents"] == 260
    for changes in [{"remaining_allowance_cents": None}, {"activation": "unknown"}]:
        result = calculate(dict(rule, **changes), 10000, "electronics", DAY)
        assert result["gross_reward_cents"] == 100
        assert result["conditional"]
    unknown_category = calculate(rule, 10000, None, DAY)
    assert unknown_category["conditional"] and unknown_category["gross_reward_cents"] == 100


def test_inactive_bonus_fees_and_dated_terms(rule):
    for changes in [{"activation": "inactive"}, {"bonus_effective_until": "2026-12-01"}]:
        result = calculate(dict(rule, **changes), 10000, "electronics", DAY)
        assert result["gross_reward_cents"] == 100
    cost = calculate(dict(rule, fee_cents=300, interest_cents=10), 10000, "electronics", DAY)
    assert cost["net_reward_cents"] == -50
    assert any("exceed" in assumption for assumption in cost["assumptions"])
    unknown = calculate(dict(rule, interest_cents=None), 10000, "electronics", DAY)
    assert unknown["conditional"]
    with pytest.raises(ValueError):
        calculate(dict(rule, effective_until="2026-11-30"), 10000, "electronics", DAY)


def test_independent_posting_and_deduplication(db):
    quote = rewards.recommend(db, USER, PURCHASE)
    posting_id = "issuer-demo-laptop-001"
    with pytest.raises(ValueError):
        rewards.verify_posting(db, USER, quote["id"], "not-posted")
    mismatch = rewards.recommend(db, USER, dict(PURCHASE, amount_cents=150000))
    with pytest.raises(ValueError):
        rewards.verify_posting(db, USER, mismatch["id"], posting_id)
    posted = rewards.verify_posting(db, USER, quote["id"], posting_id)
    assert posted["created"] and posted["rewards_earned_cents"] == 7495
    assert posted["additional_rewards_earned_cents"] == 5246
    duplicate = rewards.verify_posting(db, USER, quote["id"], posting_id)
    assert not duplicate["created"]
    assert rewards.totals(db, USER)["rewards_earned_cents"] == 7495
