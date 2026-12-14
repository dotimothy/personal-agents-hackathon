"""Recover inbound demo messages while a Photon webhook is delayed."""
import asyncio
import http.client
import json
import logging
import sqlite3
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from backend.integrations import photon_protocol

log = logging.getLogger(__name__)


class HistoryUnavailable(OSError):
    def __init__(self, status, retry_after):
        super().__init__(f"Photon message history returned HTTP {status}")
        self.retry_after = retry_after


def read_page(config, token):
    query = dict(spaceId=config.space_id, perspectiveUserId=config.agent_id, order="desc", pageSize=20)
    if token:
        query["pageToken"] = token
    connection = http.client.HTTPSConnection("api.photon.codes", timeout=5)
    try:
        connection.request("GET", f"/v1/projects/{config.project_id}/messages?{urlencode(query)}", headers={
            "Authorization": "Bearer " + config.api_key, "Photon-Version": photon_protocol.VERSION,
        })
        response = connection.getresponse()
        if response.status != 200:
            raise HistoryUnavailable(response.status, photon_protocol._delay(response.getheader("Retry-After")))
        return json.loads(response.read(2 * 1024 * 1024))
    finally:
        connection.close()


def reconcile(config, since, receive, fetch=read_page):
    # Photon disallows a timestamp filter on a participant-scoped space query.
    # Read newest first until the previous window, then enqueue in send order.
    pending = []
    token = None
    seen_tokens = set()
    while True:
        page = fetch(config, token)
        passed_window = False
        for item in page["items"]:
            try:
                created = datetime.fromisoformat(item["createdAt"])
            except (ValueError, TypeError, KeyError):
                continue
            if created.tzinfo is None:
                continue
            if created < since:
                passed_window = True
                break
            try:
                message = photon_protocol.inbound_message(item, config, not_before=since)
            except (PermissionError, ValueError):
                continue
            if message:
                pending.append(message)
        token = page.get("nextPageToken")
        if passed_window or not token:
            break
        if token in seen_tokens:
            raise ValueError("Repeated Photon history cursor.")
        seen_tokens.add(token)
    for message in reversed(pending):
        receive(config, dict(message, event_id="history:" + message["message_id"]))


async def follow(config, stop, session_start, receive):
    since = session_start
    delay = 3
    while not stop.is_set():
        started = datetime.now(UTC)
        try:
            await asyncio.to_thread(reconcile, config, since, receive)
            since = max(session_start, started - timedelta(seconds=30))
            delay = 3
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, http.client.HTTPException) as error:
            log.warning("Photon message history temporarily unavailable.")
            delay = max(min(60, delay * 2), getattr(error, "retry_after", None) or 0)
        try:
            await asyncio.wait_for(stop.wait(), timeout=delay)
        except TimeoutError:
            pass
