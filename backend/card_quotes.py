"""Expose a delivered recommendation as a mission, independently of settlement."""

import json

from backend import rewards, store

MISSION = "card_recommendation"


def latest_event(db, user_id):
    return db.execute(
        """SELECT timestamp,revision,payload FROM events
           WHERE user_id=? AND mission_id=? AND type='rewards.recommended'
           ORDER BY event_id DESC LIMIT 1""", (user_id, MISSION),
    ).fetchone()


def recommend(db, user_id, values):
    quote = rewards.recommend(db, user_id, values)
    best = next(card for card in quote["ranked_cards"] if card["card_id"] == quote["best_card_id"])
    previous = latest_event(db, user_id)
    payload = {
        "quote_id": quote["id"], "best_alias": best["alias"],
        "potential_rewards_cents": best["net_reward_cents"],
        "incremental_reward_cents": quote["incremental_reward_cents"],
        "conditional": quote.get("conditional", False),
    }
    db.execute(
        """INSERT INTO events(type,mission_id,user_id,timestamp,revision,payload)
           VALUES('rewards.recommended',?,?,?,?,?)""",
        (MISSION, user_id, store.now(), previous["revision"] + 1 if previous else 1, json.dumps(payload)),
    )
    return quote


def mission(event, user_id):
    return dict(
        id=MISSION, user_id=user_id, title="Compare My Cards", category="optimize",
        mission_type="recommend_card", merchant="Demo Wallet", status="completed", progress=100,
        currency="USD", estimated_annual_savings_cents=0, potential_recovery_cents=0,
        verified_recovery_cents=0, current_action="Card Recommendation Delivered",
        provider="local_reward_rules", integration_mode="offline", merchant_environment="sandbox",
        animation="comparing_cards", authorization_status="read_only", authorization_id=None,
        evidence_ids=[], attempt_count=0, next_action_at=None, error=None,
        revision=event["revision"], created_at=event["timestamp"], updated_at=event["timestamp"], terms=None,
    )


def evidence(event):
    payload = json.loads(event["payload"])
    value = payload["potential_rewards_cents"] / 100
    return dict(source="Fictional Wallet Rules", simulation=True, timestamp=event["timestamp"],
                confirmation_reference=payload["quote_id"],
                observed_state=f"{payload['best_alias']} has estimated net rewards of ${value:.2f} for this purchase.")
