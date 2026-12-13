import pytest
from fastapi.testclient import TestClient

from backend import store
from backend.api import app, process_local_mail

CLIENT = {"X-Recoup-Client": "dashboard"}


@pytest.mark.parametrize("photon_enabled", ["0", "1"])
def test_local_mail_is_primary_and_requires_exact_approval(tmp_path, monkeypatch, photon_enabled):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.db"))
    monkeypatch.setenv("RECOUP_PHOTON_ENABLED", photon_enabled)
    monkeypatch.setenv("PRIMITIVE_API_KEY", "irrelevant-fixture-key")
    store.initialize()
    client = TestClient(app, base_url="http://127.0.0.1")
    assert client.get("/integrations/health").json()["email"] == {
        "provider": "local_mail", "simulation": True, "status": "ready"}
    start = client.get("/mail").json()
    approval = {"revision": start["refund"]["revision"]}
    route = "/mail/refund-request"
    assert client.post(route, json=approval).status_code == 403
    assert client.post(route, headers=CLIENT, json=dict(approval, recipient="other@demo.invalid")).status_code == 422
    inquiry = client.post("/messages", headers=CLIENT, json={"content": "Get my laptop refund"})
    assert "approve" in inquiry.json()["content"]
    assert len(client.get("/mail").json()["messages"]) == 1
    sent = client.post(route, headers=CLIENT, json=approval)
    assert sent.status_code == 200
    assert sent.json()["refund"]["status"] == "awaiting_merchant"
    assert client.post(route, headers=CLIENT, json=approval).status_code == 409
    process_local_mail()
    store.initialize()
    assert len(client.get("/mail").json()["messages"]) == 3
    assert client.get("/dashboard").json()["verified_recovery_cents"] == 0
