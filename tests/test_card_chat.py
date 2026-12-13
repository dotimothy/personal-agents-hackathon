import sqlite3

import pytest

from backend.card_chat import reply


@pytest.fixture
def chat():
    db = sqlite3.connect(":memory:")
    calls = []

    def recommend(db, user, purchase):
        calls.append((user, purchase))
        cards = []
        for alias, gross in [("Demo A", 7495), ("Demo B", 4497), ("Demo C", 2998), ("Demo D", 2249)]:
            cards.append(dict(card_id=alias, alias=alias, gross_reward_cents=gross,
                              fees_cents=0, net_reward_cents=gross, assumptions=["No fees."]))
        return dict(best_card_id="Demo A", default_card_id="Demo D",
                    incremental_reward_cents=5246, ranked_cards=cards)

    def send(content, user="demo"):
        return reply(db, user, content, recommend_fn=recommend)

    yield send, calls
    db.close()


def test_flagship_demo(chat):
    send, calls = chat
    message = send("I'm buying a $1,499 laptop. Which card should I use?")
    assert calls == [("demo", {"amount_cents": 149900, "currency": "USD", "category": "electronics"})]
    assert all(value in message for value in ("$74.95 gross", "$44.97 gross", "$29.98 gross",
                                               "$22.49 net", "$52.46", "fictional", "planned purchase"))
    assert message.index("1. Demo A") < message.index("4. Demo D")


def test_follow_up_resolves_in_either_order_and_is_user_scoped(chat):
    send, calls = chat
    assert "amount" in send("Which card should I use for a laptop?", "alice")
    assert "category" in send("Which card should I use for $25.99?", "bob")
    assert not calls
    send("Groceries", "bob")
    send("1,499", "alice")
    assert calls == [
        ("bob", {"amount_cents": 2599, "currency": "USD", "category": "groceries"}),
        ("alice", {"amount_cents": 149900, "currency": "USD", "category": "electronics"}),
    ]
    assert send("$1500", "alice") is None


@pytest.mark.parametrize("amount", ["$12 or $25", "$12 or 25", "€130", "CAD $100", "$0", "$12.350", "$1.5k", "-$80", "$1,49", "$50 million"])
def test_ambiguous_or_unsupported_amount_is_clarified(chat, amount):
    send, calls = chat
    assert "amount" in send(f"Which card for my {amount} laptop?")
    assert not calls
    send("$90.01")
    assert calls[0][1]["amount_cents"] == 9001


def test_category_ambiguity_and_topic_change(chat):
    send, calls = chat
    assert "category" in send("Which card should I use for $500 for dining or a laptop?")
    assert send("Cancel my gym membership") is None
    assert send("electronics") is None
    assert not calls


def test_new_purchase_replaces_incomplete_question(chat):
    send, calls = chat
    send("Which card for $100?")
    assert "amount" in send("Which card for my laptop?")
    send("48")
    assert calls[0][1]["amount_cents"] == 4800
