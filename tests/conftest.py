"""Shared stateful local merchant fixture."""
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from urllib.request import urlopen

import pytest


@pytest.fixture(autouse=True)
def manual_approval_fixtures(monkeypatch):
    """Manual-flow fixtures exercise approval controls. Default-demo tests clear this override."""
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE", "0")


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
