"""Wire fixtures for the Photon 2026-07-01 direct-space contract."""
import base64
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import pytest

from backend.integrations import photon_protocol as photon


def identifier(kind, n):
    return f"pho_{kind}_{n:026d}"


RAW_KEY = b"local-test-material-for-hmac-only"
CONFIG = SimpleNamespace(
    signing_secret="whsec_" + base64.b64encode(RAW_KEY).decode(),
    api_key="test-key", project_id=identifier("prj", 1),
    peer_id=identifier("usr", 1), agent_id=identifier("usr", 2), space_id=identifier("spc", 1),
)


def event(text="How much have you saved me?"):
    user = dict(projectId=CONFIG.project_id, platform="imessage")
    peer = dict(user, id=CONFIG.peer_id, kind="human")
    agent = dict(user, id=CONFIG.agent_id, kind="agent")
    space = dict(user, id=CONFIG.space_id, kind="direct", participantIds=[CONFIG.peer_id, CONFIG.agent_id])
    message = dict(user, id=identifier("msg", 1), sentBy=peer, receivedBy=agent, space=space,
                   status="received", content=dict(type="text", format="plain", text=text))
    return dict(id=identifier("evt", 1), type="message.received", source="imessage.photon",
                apiVersion="2026-07-01", timestamp="2026-12-13T12:00:00Z",
                data=dict(projectId=CONFIG.project_id, object=message))


def signed(payload, when=None, event_id=None):
    raw = json.dumps(payload, ensure_ascii=False).encode()
    event_id = event_id or payload.get("id", "test-ping")
    stamp = str(int(time.time()) if when is None else when)
    digest = hmac.new(RAW_KEY, f"{event_id}.{stamp}.".encode() + raw, hashlib.sha256).digest()
    headers = {"webhook-id": event_id, "webhook-timestamp": stamp,
               "webhook-signature": "v1," + base64.b64encode(digest).decode()}
    return raw, headers


def test_verifies_raw_body_and_event_binding():
    sample = event("Hello, café")
    raw, headers = signed(sample)
    headers["webhook-signature"] = "v1,b2xk " + headers["webhook-signature"]
    assert photon.parse_event(raw, headers, CONFIG) == {
        "event_id": sample["id"], "message_id": sample["data"]["object"]["id"], "content": "Hello, café"}
    with pytest.raises(PermissionError):
        photon.parse_event(raw + b" ", headers, CONFIG)
    with pytest.raises(ValueError):
        photon.parse_event(*signed(sample, event_id=identifier("evt", 7)), CONFIG)
    for skew in (-301, 301):
        with pytest.raises(PermissionError):
            photon.parse_event(*signed(sample, when=int(time.time()) + skew), CONFIG)
    with pytest.raises(PermissionError):
        photon.parse_event(b'{"type":"webhook.ping"}', {}, CONFIG)


def test_acknowledges_signed_ping_and_unknown_event():
    assert photon.parse_event(*signed({"type": "webhook.ping"}), CONFIG) is None
    assert photon.parse_event(*signed({"type": "future.event"}), CONFIG) is None


@pytest.mark.parametrize("field,altered", [
    ("projectId", identifier("prj", 2)),
    ("sentBy", {"id": CONFIG.agent_id, "kind": "agent"}),
    ("receivedBy", {"id": identifier("usr", 3), "kind": "agent"}),
])
def test_rejects_wrong_identity(field, altered):
    sample = event()
    sample["data"]["object"][field] = altered
    with pytest.raises(PermissionError):
        photon.parse_event(*signed(sample), CONFIG)


def test_direct_space_and_optional_receiver():
    sample = event()
    message = sample["data"]["object"]
    del message["receivedBy"]
    assert photon.parse_event(*signed(sample), CONFIG)["message_id"] == message["id"]
    message["space"]["participantIds"] = []
    with pytest.raises(PermissionError):
        photon.parse_event(*signed(sample), CONFIG)
    message["space"]["participantIds"] = [CONFIG.agent_id, CONFIG.peer_id, identifier("usr", 3)]
    with pytest.raises(PermissionError):
        photon.parse_event(*signed(sample), CONFIG)


@pytest.mark.parametrize("change", [
    {"status": "dispatched"}, {"platform": "email"}, {"content": {"type": "attachment"}},
    {"content": {"type": "text", "format": "html", "text": "<p>hello</p>"}},
])
def test_skips_unsupported_messages(change):
    sample = event()
    sample["data"]["object"].update(change)
    assert photon.parse_event(*signed(sample), CONFIG) is None


def stub_server(monkeypatch, status, payload, delay=None):
    calls = []

    class Connection:
        def __init__(self, host, timeout):
            assert host == "api.photon.codes" and 0 < timeout <= 10

        def request(self, method, path, body, headers):
            calls.append((method, path, json.loads(body), headers))

        def getresponse(self):
            return SimpleNamespace(status=status, getheader=lambda name: delay,
                                   read=lambda limit: json.dumps(payload).encode()[:limit])

        def close(self):
            pass

    monkeypatch.setattr(photon.http.client, "HTTPSConnection", Connection)
    return calls


def test_send_wire_contract(monkeypatch):
    expected_id = identifier("msg", 12)
    calls = stub_server(monkeypatch, 202, {"id": expected_id})
    assert photon.send_reply(CONFIG, "Demo response", "reply:inbound-id") == expected_id
    assert len(calls) == 1
    method, path, body, headers = calls[0]
    assert (method, path) == ("POST", f"/v1/projects/{CONFIG.project_id}/messages")
    assert body == {"spaceId": CONFIG.space_id, "senderId": CONFIG.agent_id,
                    "content": {"type": "text", "format": "plain", "text": "Demo response"}}
    assert headers["Authorization"] == "Bearer " + CONFIG.api_key
    assert headers["Photon-Version"] == photon.VERSION
    assert headers["Idempotency-Key"] == "reply:inbound-id"


@pytest.mark.parametrize("status,code,retry", [
    (429, "RATE_LIMITED", True), (502, "UPSTREAM_UNAVAILABLE", True),
    (409, "IDEMPOTENCY_REQUEST_IN_PROGRESS", True), (409, "OTHER_CONFLICT", False),
    (401, "UNAUTHORIZED", False), (307, "REDIRECT", False), (202, "BAD_BODY", True),
])
def test_send_errors_and_no_redirect(monkeypatch, status, code, retry):
    calls = stub_server(monkeypatch, status, {"code": code, "detail": "sensitive details"}, "90")
    with pytest.raises(photon.SendError) as caught:
        photon.send_reply(CONFIG, "Demo response", "reply:inbound-id")
    assert caught.value.retryable is retry
    assert caught.value.retry_after == (None if status == 202 else 90)
    assert "sensitive" not in str(caught.value) and len(calls) == 1
