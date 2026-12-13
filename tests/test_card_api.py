import pytest
from fastapi.testclient import TestClient

from backend import store
from backend.api import app, read_events

HEADERS = {"X-Recoup-Client": "dashboard"}
PURCHASE = {"amount_cents": 149900, "category": "electronics", "currency": "USD"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.db"))
    store.initialize()
    return TestClient(app, base_url="http://127.0.0.1")


def test_quotes_from_chat_and_api_have_one_history_and_no_postings(client):
    initial = client.get("/dashboard").json()
    response = client.post("/rewards/recommend", headers=HEADERS, json=PURCHASE)
    assert response.status_code == 200, response.text
    quote = response.json()
    assert [c["net_reward_cents"] for c in quote["ranked_cards"]] == [7495, 4497, 2998, 2249]
    assert quote["incremental_reward_cents"] == 5246
    response = client.post("/messages", headers=HEADERS, json={"content": "Which card should I use for a $1,499 laptop?"})
    assert "$52.46" in response.json()["content"]
    store.initialize()
    history = client.get("/rewards/history").json()
    assert len(history) == 2 and history[-1]["id"] == quote["id"]
    after = client.get("/dashboard").json()
    assert after["missions"][0] == initial["missions"][0]
    assert after["missions"][1]["mission_type"] == "recommend_card"
    assert after["potential_rewards_cents"] == 7495
    for field in ("rewards_earned_cents", "additional_rewards_earned_cents",
                  "verified_recovery_cents", "estimated_annual_savings_cents"):
        assert initial[field] == after[field] == 0
    events = [event for event in read_events(0) if event["type"] == "rewards.recommended"]
    assert [event["revision"] for event in events] == [1, 2]
    assert all(event["mission_id"] == "card_recommendation" for event in events)
    assert client.get("/missions/card_recommendation/evidence").json()[0]["confirmation_reference"] == history[0]["id"]


def test_wallet_mutations_validate_fields_and_persist(client):
    assert client.post("/rewards/recommend", json=PURCHASE).status_code == 403
    assert client.post("/rewards/recommend", json=dict(PURCHASE, amount_cents=0), headers=HEADERS).status_code == 422
    assert client.post("/cards", json={"alias": "Test", "product_id": "product_a", "card_number": "invalid"},
                       headers=HEADERS).status_code == 422
    cards = client.get("/cards").json()
    assert len(cards) == 4 and len(client.get("/cards/products").json()) == 4
    card = cards[0]
    url = "/cards/" + card["id"]
    assert client.patch(url, json={"alias": "Test Alias", "is_default": True}, headers=HEADERS).status_code == 200
    assert client.delete(url, headers=HEADERS).status_code == 200
    store.initialize()
    assert len(client.get("/cards").json()) == 3
    assert client.post("/cards", json={"alias": "Replacement", "product_id": card["product_id"]},
                       headers=HEADERS).status_code == 201
    assert len(client.get("/cards").json()) == 4
