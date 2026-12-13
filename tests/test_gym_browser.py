"""Exercise the synthetic merchant with real Chromium and isolated SQLite state."""

import os
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import contextmanager
from urllib.request import urlopen

import pytest

from backend.gym_browser import TermsChanged, cancel_membership, merchant_page, read_membership


@pytest.fixture
def portal(tmp_path, monkeypatch):
    @contextmanager
    def start(**variants):
        database = tmp_path / "gym.sqlite3"
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = str(listener.getsockname()[1])
            monkeypatch.setenv("RECOUP_MERCHANT_PORT", port)
            env = dict(os.environ, RECOUP_MERCHANT_DB_PATH=str(database),
                       RECOUP_GYM_FALSE_SUCCESS="0", RECOUP_GYM_HIDDEN_FEE="0")
            env.update(variants)
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "mock_merchants.app:app",
                 "--fd", str(listener.fileno()), "--no-access-log"],
                pass_fds=(listener.fileno(),), env=env,
            )
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    pytest.fail("Fixture portal failed to start")
                try:
                    with urlopen(f"http://127.0.0.1:{port}/health", timeout=.4) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.05)
            else:
                pytest.fail("Fixture portal startup timed out")
            yield database
        finally:
            proc.terminate()
            proc.wait(timeout=5)
    return start


def test_verified_cancellation_survives_restart(portal):
    with portal():
        assert read_membership()["status"] == "active"
        receipt = cancel_membership()
        assert receipt["status"] == "cancelled"
        assert receipt["confirmation_reference"]
    with portal():
        assert read_membership() == receipt
        assert cancel_membership() == receipt


def test_independent_read_exposes_false_success(portal):
    with portal(RECOUP_GYM_FALSE_SUCCESS="1"):
        assert cancel_membership()["status"] == "cancelled"
        assert read_membership()["status"] == "active"


def test_fee_disclosed_on_review_blocks_submission(portal):
    with portal(RECOUP_GYM_HIDDEN_FEE="1", RECOUP_GYM_NEW_LABELS="1"):
        assert read_membership()["fee_cents"] == 0
        with pytest.raises(TermsChanged):
            cancel_membership()
        assert read_membership()["status"] == "active"


def test_stale_review_cannot_commit(portal):
    with portal() as database, merchant_page() as page:
        page.get_by_role("link", name="Review Cancellation").click()
        with sqlite3.connect(database) as db:
            db.execute("UPDATE membership SET effective_date='2027-02-01' WHERE id=1")
        with page.expect_response(lambda response: response.url.endswith("/gym/cancel")) as result:
            page.get_by_role("button", name="Confirm Cancellation").click()
        assert result.value.status == 409
        assert read_state(database) == "active"


def read_state(database):
    with sqlite3.connect(database) as db:
        return db.execute("SELECT status FROM membership WHERE id=1").fetchone()[0]
