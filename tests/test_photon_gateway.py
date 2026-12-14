"""A synthetic Photon round trip using the real webhook and shared chat store."""
import time

import pytest
from fastapi.testclient import TestClient

from backend import store
from backend.api import app as dashboard_api
from backend.integrations import photon_gateway as gateway
from backend.integrations import photon_protocol as protocol
from test_photon_protocol import CONFIG, event, identifier, signed


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.db"))
    store.initialize()
    with store.database(write=True) as db:
        gateway.initialize(db)
    return tmp_path


def test_signed_phone_message_shares_dashboard_quote_and_sends_one_reply(database, monkeypatch):
    sent = []

    def capture(config, content, key):
        assert config.space_id == CONFIG.space_id
        sent.append((content, key))
        return identifier("msg", 2)

    monkeypatch.setattr(gateway.photon_config, "load_config", lambda: CONFIG)
    monkeypatch.setattr(protocol, "send_reply", capture)
    api = TestClient(dashboard_api, base_url="http://127.0.0.1")
    message = event("Which card should I use for a $1,499 laptop?")
    body, headers = signed(message)
    with TestClient(gateway.app) as client:
        path = "/webhooks/photon"
        assert client.get("/dashboard").status_code == 404
        assert client.post(path, content=body).status_code == 403
        assert client.post(path, content=body, headers=headers).status_code == 200
        assert client.post(path, content=body, headers=headers).status_code == 200
        # Provider redelivery with a distinct event ID for the same incoming message.
        message["id"] = identifier("evt", 2)
        body, headers = signed(message)
        assert client.post(path, content=body, headers=headers).status_code == 200
        deadline = time.monotonic() + 5
        while not sent and time.monotonic() < deadline:
            time.sleep(0.05)
    assert len(sent) == 1
    outbound = sent[0][0]
    assert all(fragment in outbound for fragment in ("$74.95", "$52.46", "Card A", "Card D"))
    assert "simulation" not in outbound.lower() and "fictional" not in outbound.lower()
    assert len(outbound) < 250
    assert api.get("/messages").json()[-1]["content"] == sent[0][0]
    assert len(api.get("/rewards/history").json()) == 1
    assert api.get("/dashboard").json()["rewards_earned_cents"] == 0
    with store.database() as db:
        assert db.execute("SELECT state FROM photon_replies").fetchone()[0] == "accepted"


def test_restart_reuses_key_and_stops_before_provider_deduplication_expires(database):
    inbound = {"event_id": "evt-1", "message_id": "msg-1", "content": "How much have you saved me?"}
    gateway.receive(CONFIG, inbound)
    attempts = []

    def interrupted(config, content, key):
        attempts.append((content, key))
        # Abrupt worker exit after request, before the provider result was recorded.
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        gateway.deliver_one(CONFIG, send=interrupted, now=100)
    assert not gateway.deliver_one(CONFIG, send=interrupted, now=120)
    with pytest.raises(KeyboardInterrupt):
        gateway.deliver_one(CONFIG, send=interrupted, now=165)
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert not gateway.deliver_one(CONFIG, send=interrupted, now=100 + 24 * 3600)
    with store.database() as db:
        assert db.execute("SELECT state FROM photon_replies").fetchone()[0] == "paused"


def test_phone_approval_completes_a_controlled_gym_cancellation(database, monkeypatch, portal):
    captured = []
    monkeypatch.setattr(gateway.photon_config, "load_config", lambda: CONFIG)

    def capture(config, text, key):
        captured.append(text)
        return identifier("msg", 500 + len(captured))

    monkeypatch.setattr(protocol, "send_reply", capture)

    def post(client, number, text):
        payload = event(text)
        payload["id"] = identifier("evt", number)
        payload["data"]["object"]["id"] = identifier("msg", number)
        body, headers = signed(payload)
        return client.post("/webhooks/photon", content=body, headers=headers)

    def wait_status(api, status):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            mission = api.get("/missions/gym_cancellation").json()
            if mission["status"] == status:
                return mission
            time.sleep(0.1)
        pytest.fail(f"Mission did not reach {status}: {mission['status']}")

    with portal(), TestClient(dashboard_api, base_url="http://127.0.0.1") as api, TestClient(gateway.app) as client:
        mission = wait_status(api, "awaiting_approval")
        decision = f"Approve Gym {mission['revision']}"
        assert post(client, 9, "What are my transcations?").status_code == 200
        assert post(client, 10, "Can you help me save money?").status_code == 200
        deadline = time.monotonic() + 5
        while len(captured) < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert "Demo Internet · $89.99" in captured[0]
        assert decision in captured[1] and "$0.00" in captured[1] and "$240.00" in captured[1]
        assert not api.get("/auto-mode").json()["enabled"]
        assert api.get("/missions/gym_cancellation").json()["attempt_count"] == 0
        for _ in range(2):
            assert post(client, 11, decision).status_code == 200
        assert wait_status(api, "completed")["attempt_count"] == 1
        totals = api.get("/dashboard").json()
        assert totals["estimated_annual_savings_cents"] == 60000
        assert totals["verified_recovery_cents"] == 0


def test_history_and_delayed_webhook_create_one_request_per_message(database):
    from datetime import datetime
    from backend.integrations import photon_history

    since = datetime.fromisoformat("2026-12-13T12:00:00Z")
    def item(index, stamp):
        return dict(event()["data"]["object"], id=identifier("msg", index), createdAt=stamp)
    first = item(11, "2026-12-13T12:00:00Z")
    second = item(12, "2026-12-13T12:00:01Z")
    outsider = dict(second, id=identifier("msg", 13), sentBy=dict(second["sentBy"], id=identifier("usr", 9)))
    pages = {None: {"items": [outsider, second], "nextPageToken": "older"},
             "older": {"items": [first, item(10, "2026-12-13T11:59:59Z")]}}
    for _ in range(2):
        photon_history.reconcile(CONFIG, since, gateway.receive, lambda c, token: pages[token])
    payload = event()
    payload["data"]["object"] = first
    gateway.receive(CONFIG, protocol.parse_event(*signed(payload), CONFIG, include_platform=True))
    with store.database() as db:
        assert [row[0] for row in db.execute("SELECT remote_id FROM board_requests ORDER BY id")] == [first["id"], second["id"]]
        assert db.execute("SELECT COUNT(*) FROM photon_incoming").fetchone()[0] == 2
