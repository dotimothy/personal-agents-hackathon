import json

import pytest

from backend import conversation, store

TERMS = {"fee_cents": 0, "effective_date": "2027-01-01", "monthly_price_cents": 5000}


@pytest.fixture
def db(monkeypatch, tmp_path):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "conversation.sqlite3"))
    store.initialize()
    with store.database(write=True) as connection:
        connection.execute("UPDATE mission SET terms=? WHERE id=?", (json.dumps(TERMS), store.MISSION))
        store.transition(connection, "awaiting_approval", "mission.awaiting_approval")
        yield connection


def send(db, text, identity="fixture-bound-identity"):
    return conversation.respond(db, text, channel="photon", photon_identity=identity)["content"]


@pytest.mark.parametrize(("decision", "status"), [("Approve", "queued"), ("Reject", "rejected")])
def test_bound_decision_links_shared_reply_and_is_single_use(db, decision, status):
    rev = store.current(db)["revision"]
    command = f"{decision} Gym {rev}"
    prompt = send(db, "Cancel my gym membership")
    assert "Simulation" not in prompt
    for requirement in ("$50.00 monthly", "$0.00 cancellation fee", TERMS["effective_date"], command):
        assert requirement in prompt
    prior = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    result = send(db, command)
    assert "Simulation" not in result
    assert db.execute("SELECT content FROM messages ORDER BY id DESC LIMIT 1").fetchone()[0] == result
    assert db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == prior + 2
    assert store.current(db)["status"] == status
    assert "current gym membership terms" in send(db, command)
    events = [json.loads(row[0]) for row in db.execute("SELECT payload FROM events WHERE type='message.created'")]
    assert len(events) == 6 and all(event["channel"] == "photon" for event in events)


def test_channel_and_identity_scope(db):
    rev = store.current(db)["revision"]
    command = f"Approve Gym {rev}"
    with pytest.raises(ValueError, match="identity"):
        conversation.respond(db, command, channel="photon")
    conversation.respond(db, "Cancel my gym membership")
    assert "current gym membership terms" in send(db, command)
    send(db, "Check my gym membership")
    assert "approval controls" in conversation.respond(db, command)["content"]
    assert "current gym membership terms" in send(db, command, "different-binding")
    assert "exact decision" in send(db, f"{command} and change my plan")
    assert store.current(db)["status"] == "awaiting_approval"
    assert not db.execute("SELECT 1 FROM approvals").fetchone()


@pytest.mark.parametrize("modification", ["revision", "expiry", "terms"])
def test_changed_and_expired_offers_require_a_new_prompt(db, modification):
    rev = store.current(db)["revision"]
    send(db, "Check gym")
    if modification == "revision":
        store.transition(db, "awaiting_approval", "mission.awaiting_approval")
    elif modification == "terms":
        db.execute("UPDATE mission SET terms=?", (json.dumps(dict(TERMS, fee_cents=1750)),))
    else:
        db.execute("UPDATE photon_consent_prompts SET expires_at=unixepoch()-1")
    assert "current gym membership terms" in send(db, f"Approve Gym {rev}")
    assert store.current(db)["status"] == "awaiting_approval"
    assert not db.execute("SELECT 1 FROM approvals").fetchone()


def test_shared_card_quote_and_ledger_answers(db):
    assert "$52.46" in send(db, "Which card should I use for my $1,499 laptop?")
    assert "$0.00" in conversation.respond(db, "How much have I saved?")["content"]


def test_cancellation_status_answers_without_starting_or_approving_a_mission(db):
    revision = store.current(db)["revision"]
    assert "waiting for your approval" in send(db, "Is it cancelled?")
    assert store.current(db)["revision"] == revision
    assert not db.execute("SELECT 1 FROM photon_consent_prompts").fetchone()

    store.transition(db, "completed", "mission.completed")
    assert "confirmed your cancellation" in send(db, "Did you cancel it?")


def test_transaction_lookup_is_scoped_and_answers_empty_history(db):
    db.execute("UPDATE transactions SET user_id='someone_else' WHERE user_id=?", (store.USER,))
    assert "history is empty" in send(db, "What are my transactions?")
    assert not db.execute("SELECT 1 FROM approvals").fetchone()


def test_model_route_cannot_turn_consent_into_a_merchant_action(db):
    from backend.integrations.openai_chat import ChatRoute
    result = conversation.respond(db, "go on", channel="photon", photon_identity="test",
                                  route=ChatRoute(intent="conversation", reply="Approve Gym 2", purchase=None))
    assert result["content"] == "Approve Gym 2"
    assert not db.execute("SELECT 1 FROM approvals").fetchone()
    assert store.current(db)["status"] == "awaiting_approval"


def test_web_chat_uses_openai_route_and_records_provider(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.api import app
    from backend.integrations import openai_chat

    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "model-route.sqlite3"))
    store.initialize()
    calls = []
    def route(content, channel):
        calls.append(content)
        return openai_chat.ChatRoute(intent="conversation", reply="Your latest charge was $89.99 at Demo Internet.", purchase=None)
    monkeypatch.setattr(openai_chat, "route", route)
    api = TestClient(app, base_url="http://127.0.0.1")
    result = api.post("/messages", headers={"X-Recoup-Client": "dashboard"},
                      json={"content": "What hit my account lately?"})
    assert calls == ["What hit my account lately?"]
    assert result.json()["content"] == "Your latest charge was $89.99 at Demo Internet."
    assert api.get("/dashboard").json()["last_chat_provider"] == "openai"


def test_agent_can_answer_hypothetical_without_triggering_keyword_workflow(db):
    from backend import savings_activity
    from backend.integrations.openai_chat import ChatRoute
    turn = ChatRoute(intent="conversation", reply="I would compare recurring bills and check plan prices.", purchase=None)
    text = conversation.respond(db, "What happens if I say save me money?", route=turn)["content"]
    assert text == turn.reply
    assert savings_activity.latest(db) is None


def test_agent_authors_saved_quote_and_uses_channel_context(tmp_path, monkeypatch):
    from backend.integrations import openai_chat
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "wallet.db"))
    monkeypatch.setenv("RECOUP_OPENAI_ENABLED", "1")
    monkeypatch.setattr(openai_chat, "provider_key", lambda name: "fixture")
    store.initialize()
    contexts = []
    def generate(context, schema, key):
        contexts.append(context)
        if schema is openai_chat.ChatRoute:
            return schema(intent="card", purchase={"amount_cents":149900, "currency":"USD", "category":"electronics"},
                          reply="I’ll compare the wallet.")
        assert "$74.95" in context["authoritative_card_result"]
        return schema(reply="Card A earns an estimated $74.95 on that laptop, $52.46 more than your default.")
    monkeypatch.setattr(openai_chat, "_generate", generate)
    content = "Which one for my $1,499 laptop?"
    route = conversation.route_message(content, channel="photon")
    with store.database(write=True) as db:
        assert not db.execute("SELECT 1 FROM reward_quotes").fetchone()
        reply = conversation.respond(db, content, channel="photon", photon_identity="fixture", route=route)
        assert reply["content"] == route.reply and db.execute("SELECT count(*) FROM reward_quotes").fetchone()[0] == 1
    assert contexts[0]["channel"] == "photon" and contexts[0]["transactions"]
