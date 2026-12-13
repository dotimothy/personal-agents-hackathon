from fastapi.testclient import TestClient

from backend import store
from backend.api import app


def test_permission_route_is_scoped_and_revision_guarded(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "auto.db"))
    store.initialize()
    client = TestClient(app, base_url="http://127.0.0.1")
    initial = client.get("/auto-mode").json()
    assert initial["enabled"] is False and initial["allow_gym_cancel"] is False
    scan_only = {"enabled": True, "allow_gym_cancel": False, "revision": initial["revision"]}
    assert client.put("/auto-mode", json=scan_only).status_code == 403
    headers = {"X-Recoup-Client": "dashboard"}
    assert client.put("/auto-mode", headers=headers, json=dict(scan_only, max_fee_cents=100)).status_code == 422
    assert client.put("/auto-mode", headers=headers, json=scan_only).status_code == 200
    assert client.put("/auto-mode", headers=headers, json=scan_only).status_code == 409
    saved = client.get("/auto-mode").json()
    assert saved["scope"] is None and saved["allow_gym_cancel"] is False
    assert client.get("/dashboard").json()["missions"][0]["account_id"] == store.ACCOUNT
