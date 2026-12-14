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
    def route(content, channel, *, binding=None):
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


def test_followup_context_uses_same_conversation_and_verified_receipt(tmp_path, monkeypatch):
    from backend import moving
    from backend.integrations import openai_chat
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "followup.sqlite3"))
    monkeypatch.setenv("RECOUP_OPENAI_ENABLED", "1")
    monkeypatch.setattr(openai_chat, "provider_key", lambda _: "fixture")
    store.initialize()
    with store.database(write=True) as db:
        send(db, "I'm moving to San José", "my-thread")
        row = db.execute("SELECT * FROM move_orders").fetchone()
        moving.progress(db, row, "old_cancelled")
        db.execute("UPDATE move_orders SET status='old_cancelled', services=?",
                   (json.dumps([{"merchant":"Demo Internet", "kind":"internet"}]),))
        send(db, "What were my cancellation fees?", "my-thread")
        send(db, "Hello from elsewhere", "another-thread")
        evidence = store.evidence(db, "Demo Fitness Membership Page", "Cancelled", "fixture-receipt")
        db.execute("INSERT INTO financial_results VALUES(?,?,?,?)", (store.MISSION,"annual_savings",60000,evidence))
        db.execute("UPDATE mission SET status='completed',terms=?", (json.dumps(TERMS),))
        answer = send(db, "Can I get proof of my gym cancellation?", "my-thread")
        assert "fixture-receipt" in answer and "$600.00" in answer

    contexts = []
    def generate(context, schema, key):
        contexts.append(context)
        return schema(intent="conversation", purchase=None, reply="The old end order was confirmed.")
    monkeypatch.setattr(openai_chat, "_generate", generate)
    for binding in ("my-thread", "another-thread"):
        assert conversation.route_message("What about the other one?", "photon", binding=binding)
    own, other = contexts
    assert own["move_plan"]["status"] == "old_cancelled" and own["move_plan"]["city"] == moving.CITY
    assert other["move_plan"] is None
    assert own["verified_gym_cancellation"]["confirmation_reference"] == "fixture-receipt"
    assert any("cancellation fees" in row["content"] for row in own["recent_conversation"])
    assert all("elsewhere" not in row["content"] for row in own["recent_conversation"])
    assert all("cancellation fees" not in row["content"] for row in other["recent_conversation"])


def test_paraphrased_replacement_order_is_bound_to_confirmed_plan(tmp_path, monkeypatch):
    from backend import moving
    from backend.integrations import openai_chat
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "replacement.sqlite3"))
    monkeypatch.setenv("RECOUP_OPENAI_ENABLED", "1")
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE", "1")
    monkeypatch.setattr(openai_chat, "provider_key", lambda _: "fixture")
    store.initialize()
    with store.database(write=True) as db:
        send(db, "I'm moving to San José", "thread")
        db.execute("UPDATE move_orders SET status='old_cancelled', services=?",
                   (json.dumps([{"merchant":"Demo Internet","kind":"internet"},
                                {"merchant":"River City Electric","kind":"electricity"}]),))

    selection = {"services":["electricity"], "destination":"existing_plan_city", "explicit_order":True}
    def generate(context, schema, key, **options):
        if schema is openai_chat.ChatRoute:
            return schema(intent="move_enrollment", purchase=None, reply="I can check that plan.")
        return schema(**selection)
    monkeypatch.setattr(openai_chat, "_generate", generate)
    def turn(content):
        route = conversation.route_message(content, "photon", binding="thread")
        with store.database(write=True) as db:
            reply = conversation.respond(db, content, channel="photon", photon_identity="thread", route=route)
            return moving.latest(db)["status"], reply["content"]

    assert turn("Please connect just the power there.")[0] == "old_cancelled"
    selection.update(services=["internet","electricity"], destination="unsupported")
    assert turn("Connect the pair in Portland.")[0] == "old_cancelled"
    selection.update(destination="existing_plan_city", explicit_order=False)
    assert turn("What would it cost to connect the pair?")[0] == "old_cancelled"
    selection["explicit_order"] = True
    assert turn("Please connect the pair at the destination we discussed.")[0] == "enrollment_queued"
    assert turn("Please connect the pair at the destination we discussed.")[0] == "enrollment_queued"


def test_total_adds_posted_ticket_credit_to_projected_gym_savings(db):
    from backend.integrations.openai_chat import ChatRoute
    db.execute("INSERT INTO ticket_refunds VALUES('demo_john_summit','ticket-receipt',12500)")
    evidence = db.execute("""INSERT INTO evidence(mission_id,source,timestamp,observed_state)
                             VALUES(?,?,?,'cancelled')""", (store.MISSION,'merchant',store.now())).lastrowid
    db.execute("INSERT INTO financial_results VALUES(?,?,?,?)",(store.MISSION,'annual_savings',60000,evidence))
    route = ChatRoute(intent='conversation', purchase=None, reply='You saved $840.')
    for question in ('How much did I save in total', 'How much did I save?', 'What are my total savings including the John Summit refund?'):
        reply = conversation.respond(db,question,route=route)['content']
        assert reply.startswith('$725.00') and '$125.00 cash recovered' in reply and '$600.00 projected' in reply
