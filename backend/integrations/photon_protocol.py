"""Photon Beta project webhooks and direct-space replies (2026-07-01)."""
import http.client
import json
import math
import re
import time
from collections.abc import Mapping
from datetime import datetime
from email.utils import parsedate_to_datetime

from standardwebhooks.webhooks import Webhook, WebhookVerificationError

VERSION = "2026-07-01"
TEXT_PLATFORMS = {"sms", "imessage", "telegram", "whatsapp", "whatsapp_business"}


def _valid_id(value, kind):
    return isinstance(value, str) and re.fullmatch(rf"pho_{kind}_[0-7][0-9a-hjkmnp-tv-z]{{25}}", value)


def _object(value):
    if not isinstance(value, dict):
        raise ValueError("Invalid Photon event structure.")
    return value


def _matches_user(user, user_id, kind, project, platform):
    return (user.get("id") == user_id and user.get("kind") == kind
            and user.get("projectId") == project and user.get("platform") == platform)


def parse_event(raw: bytes, headers: Mapping[str, str], config, *, not_before: datetime | None = None, include_platform=False):
    """Return normalized text after authentication. Caller durably deduplicates both IDs."""
    headers = {name.lower(): value for name, value in headers.items()}
    try:
        payload = Webhook(config.signing_secret).verify(raw, headers)
    except WebhookVerificationError:
        raise PermissionError("Invalid Photon webhook signature or timestamp.") from None
    event = _object(payload)
    event_type = event.get("type")
    if not isinstance(event_type, str) or not event_type:
        raise ValueError("Missing Photon event type.")
    if event_type != "message.received":
        # Signed deployment pings and new event types have no chat side effects.
        return None
    if event.get("apiVersion") != VERSION:
        raise ValueError("Unsupported Photon API version.")
    event_id = event.get("id")
    if not _valid_id(event_id, "evt") or event_id != headers["webhook-id"]:
        raise ValueError("Invalid Photon event ID.")
    data = _object(event.get("data"))
    message = _object(data.get("object"))
    if data.get("projectId") != config.project_id:
        raise PermissionError("This project is outside the configured conversation.")
    if event.get("source") != str(message.get("platform")) + ".photon":
        return None
    normalized = inbound_message(message, config, not_before=not_before, fallback_time=event.get("timestamp"))
    if normalized is None:
        return None
    if not include_platform:
        normalized.pop("platform")
    return {"event_id": event_id, **normalized}


def inbound_message(message, config, *, not_before=None, fallback_time=None):
    """Validate a message from a verified webhook or the authenticated Photon API."""
    message = _object(message)
    if message.get("projectId") != config.project_id:
        raise PermissionError("This project is outside the configured conversation.")
    platform = message.get("platform")
    if not isinstance(platform, str) or not platform:
        raise ValueError("Missing Photon message platform.")
    if platform not in TEXT_PLATFORMS:
        return None
    if message.get("status") != "received" or message.get("deletedAt") is not None:
        return None
    content = _object(message.get("content"))
    if content.get("type") != "text" or content.get("format") != "plain":
        return None
    space = _object(message.get("space"))
    sender = _object(message.get("sentBy"))
    if not _matches_user(sender, config.peer_id, "human", config.project_id, platform):
        raise PermissionError("The message sender is outside the configured conversation.")
    if (space.get("id") != config.space_id or space.get("kind") != "direct"
            or space.get("platform") != platform or space.get("projectId") != config.project_id):
        raise PermissionError("The space is outside the configured conversation.")
    # Photon can omit receivedBy and return an empty participant list for SMS.
    # The signed human, project and direct space already match the operator's
    # binding. Any additional routing information must also match.
    participants = space.get("participantIds")
    if not isinstance(participants, list) or any(not isinstance(item, str) for item in participants):
        raise ValueError("Invalid Photon space participant list.")
    if participants and (len(participants) != 2 or set(participants) != {config.peer_id, config.agent_id}):
        raise PermissionError("Unexpected direct-space participants.")
    receiver = message.get("receivedBy")
    if receiver is not None and not _matches_user(_object(receiver), config.agent_id, "agent", config.project_id, platform):
        raise PermissionError("Unexpected receiving agent.")
    message_id = message.get("id")
    text = content.get("text")
    if not _valid_id(message_id, "msg") or not isinstance(text, str) or not text.strip() or len(text) > 2000:
        raise ValueError("Invalid message ID or text length.")
    if not_before is not None:
        created_at = message.get("createdAt") or fallback_time
        if not isinstance(created_at, str):
            raise ValueError("Missing Photon message timestamp.")
        created = datetime.fromisoformat(created_at)
        if created.tzinfo is None:
            raise ValueError("Missing timezone on Photon message timestamp.")
        if created < not_before:
            return None
    return {"message_id": message_id, "content": text, "platform": platform}


class SendError(RuntimeError):
    def __init__(self, message, *, retryable, retry_after=None):
        super().__init__(message)
        self.retryable = retryable
        self.retry_after = retry_after


def _delay(value):
    if not value:
        return None
    if re.fullmatch(r"[0-9]{1,10}", value):
        return int(value)
    try:
        return max(0, math.ceil(parsedate_to_datetime(value).timestamp() - time.time()))
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def send_reply(config, text: str, idempotency_key: str) -> str:
    """One POST attempt. A returned ID means accepted for asynchronous delivery."""
    if not (_valid_id(config.project_id, "prj") and _valid_id(config.agent_id, "usr")
            and _valid_id(config.space_id, "spc") and isinstance(config.api_key, str)
            and re.fullmatch(r"[!-~]+", config.api_key)):
        raise SendError("Invalid Photon sender configuration.", retryable=False)
    if not isinstance(idempotency_key, str) or not re.fullmatch(r"[!-~]{1,255}", idempotency_key):
        raise SendError("Invalid Photon idempotency key.", retryable=False)
    if not isinstance(text, str) or not text.strip():
        raise SendError("A text reply is required.", retryable=False)

    body = json.dumps({"spaceId": config.space_id, "senderId": config.agent_id,
                       "content": {"type": "text", "format": "plain", "text": text}}).encode()
    headers = {"Authorization": f"Bearer {config.api_key}", "Photon-Version": VERSION,
               "Content-Type": "application/json", "Idempotency-Key": idempotency_key}
    connection = http.client.HTTPSConnection("api.photon.codes", timeout=5)
    try:
        connection.request("POST", f"/v1/projects/{config.project_id}/messages", body, headers)
        response = connection.getresponse()
        status = response.status
        delay = _delay(response.getheader("Retry-After"))
        raw = response.read(65537)
    except (OSError, http.client.HTTPException):
        raise SendError("Photon did not confirm the send.", retryable=True) from None
    finally:
        connection.close()
    try:
        payload = json.loads(raw) if len(raw) <= 65536 else None
    except (ValueError, RecursionError):
        payload = None
    if status != 202:
        in_progress = status == 409 and isinstance(payload, dict) and payload.get("code") == "IDEMPOTENCY_REQUEST_IN_PROGRESS"
        raise SendError(f"Photon returned HTTP {status}.",
                        retryable=status in {408, 429} or 500 <= status < 600 or in_progress, retry_after=delay)
    if not isinstance(payload, dict) or not _valid_id(payload.get("id"), "msg"):
        raise SendError("Photon accepted the send but returned an unreadable message ID.", retryable=True)
    return payload["id"]
