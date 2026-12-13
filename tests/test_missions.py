import pytest
from fastapi.testclient import TestClient

from backend import engine, store
from backend.api import app, read_events

CLIENT = {"X-Recoup-Client": "dashboard"}


class Gym:
    def __init__(self):
        self.member = dict(status="active", monthly_price_cents=5000, fee_cents=0,
                           effective_date="2027-01-01", confirmation_reference=None)
        self.false_success = False
        self.interrupt = False
        self.writes = 0

    def read_membership(self):
        return self.member.copy()

    def cancel_membership(self, *, expected_terms):
        assert expected_terms == {key: self.member[key] for key in expected_terms}
        self.writes += 1
        if not self.false_success:
            self.member.update(status="cancelled", confirmation_reference="demo-confirmation")
        if self.interrupt:
            raise KeyboardInterrupt
        return dict(self.member, status="cancelled")


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "demo.sqlite3"))
    store.initialize()
    return Gym(), TestClient(app, base_url="http://127.0.0.1")


def research_and_approve(gym, client):
    engine.tick(gym)
    item = client.get("/missions").json()[0]
    assert item["status"] == "awaiting_approval"
    assert item["terms"]["effective_date"] == "2027-01-01"
    path = f"/missions/{item['id']}/approve"
    assert client.post(path, json={"revision": item["revision"]}).status_code == 403
    data = {"revision": item["revision"]}
    assert client.post(path, json=data, headers=CLIENT).status_code == 200
    assert client.post(path, json=data, headers=CLIENT).status_code == 409


def test_verified_savings_and_replay(state):
    gym, client = state
    research_and_approve(gym, client)
    activity = client.get("/dashboard").json()["transaction_activity"]
    assert activity["items"] == [{"source_id": "demo_gym_dec", "label": "Cancellation Queued", "state": "working"}]
    engine.tick(gym)
    assert client.get("/dashboard").json()["estimated_annual_savings_cents"] == 0
    engine.tick(gym)
    store.initialize()
    engine.tick(gym)
    snapshot = client.get("/dashboard").json()
    assert snapshot["estimated_annual_savings_cents"] == 60000
    assert snapshot["verified_recovery_cents"] == 0
    assert snapshot["transaction_activity"]["items"] == []
    assert snapshot["missions"][0]["status"] == "completed"
    assert gym.writes == 1
    history = read_events(0)
    assert [e["event_id"] for e in read_events(history[1]["event_id"])] == [e["event_id"] for e in history[2:]]
    proof = client.get(f"/missions/{store.MISSION}/evidence").json()
    assert proof[-1]["confirmation_reference"] == "demo-confirmation"


def test_false_success_pauses(state):
    gym, client = state
    gym.false_success = True
    research_and_approve(gym, client)
    engine.tick(gym)
    engine.tick(gym)
    snapshot = client.get("/dashboard").json()
    assert snapshot["missions"][0]["status"] == "paused"
    assert snapshot["estimated_annual_savings_cents"] == 0
    client.post("/agent/scan", headers=CLIENT)
    engine.tick(gym)
    assert gym.writes == 1
    spans = client.get(f"/missions/{store.MISSION}/traces").json()
    assert spans[-1]["observed_state"] == "paused"
    assert spans[-1]["expected_state"] == "completed"
    assert spans[-1]["latency_ms"] >= 0


def test_changed_fee_pauses_before_write(state):
    gym, client = state
    research_and_approve(gym, client)
    gym.member["fee_cents"] = 100
    engine.tick(gym)
    assert client.get("/missions").json()[0]["status"] == "paused"
    assert gym.writes == 0


def test_interruption_recovers_by_read_only(state):
    gym, client = state
    research_and_approve(gym, client)
    gym.interrupt = True
    with pytest.raises(KeyboardInterrupt):
        engine.tick(gym)
    assert client.get("/missions").json()[0]["status"] == "executing"
    store.initialize()
    engine.tick(gym)
    assert gym.writes == 1
    assert client.get("/missions").json()[0]["status"] == "completed"


def test_rejection_and_chat(state):
    gym, client = state
    engine.tick(gym)
    item = client.get("/missions").json()[0]
    rejected = client.post(f"/missions/{store.MISSION}/reject", json={"revision": item["revision"]}, headers=CLIENT)
    assert rejected.json()["status"] == "rejected"
    sent = client.post("/messages", json={"content": "Cancel my gym membership"}, headers=CLIENT).json()
    assert "declined" in sent["content"].lower()
    assert client.get("/messages").json()[-1]["id"] == sent["id"]
    engine.tick(gym)
    assert gym.writes == 0


def test_clear_local_chat_keeps_missions_and_allows_new_messages(state, monkeypatch):
    monkeypatch.setenv("RECOUP_PHOTON_ENABLED", "0")
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    monkeypatch.setenv("RECOUP_OPENAI_ENABLED", "0")
    gym, client = state
    engine.tick(gym)
    client.post("/messages", json={"content": "Save me money"}, headers=CLIENT)
    before = client.get("/dashboard").json()
    assert before["savings_run"]["savings_cents"] == 24000
    assert client.get("/messages").json()
    assert client.delete("/messages").status_code == 403

    assert client.delete("/messages", headers=CLIENT).status_code == 204
    assert client.delete("/messages", headers=CLIENT).status_code == 204
    store.initialize()
    assert client.get("/messages").json() == []
    after = client.get("/dashboard").json()
    assert after["missions"] == before["missions"]
    assert after["savings_run"] == before["savings_run"]
    assert after["last_chat_provider"] is None
    assert sum(event["type"] == "message.history_cleared" for event in read_events(0)) == 1

    client.post("/messages", json={"content": "Hello"}, headers=CLIENT)
    assert [item["role"] for item in client.get("/messages").json()] == ["user", "assistant"]
    monkeypatch.setenv("RECOUP_PHOTON_ENABLED", "1")
    assert client.delete("/messages", headers=CLIENT).status_code == 409
    assert len(client.get("/messages").json()) > 2
