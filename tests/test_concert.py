import sqlite3

import pytest

from backend import concert, conversation, gym_browser, store


@pytest.mark.parametrize("refundable", [True, False])
def test_concert_cancellation(portal, monkeypatch, tmp_path, refundable):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.db"))
    monkeypatch.setenv("RECOUP_PROVIDERS","0")
    store.initialize()
    with portal() as merchant:
        if not refundable:
            with sqlite3.connect(merchant) as db:
                db.execute("UPDATE concert_order SET refundable=0")
        with store.database(write=True) as db:
            conversation.respond(db,"Don't cancel my John Summit ticket.")
            assert db.execute("SELECT COUNT(*) FROM concert_cancellations").fetchone()[0] == 0
            conversation.respond(db,"Cancel my John Summit ticket.")
        concert.tick()
        with store.database(write=True) as db:
            row = db.execute("SELECT * FROM concert_cancellations").fetchone()
            assert row["state"] == ("cancelled" if refundable else "paused")
            assert bool(row["receipt"]) == refundable
            assert store.dashboard(db)["verified_recovery_cents"] == 0
            if refundable:
                assert "$125.00 refund pending" in concert.status(db)
                db.execute("UPDATE concert_cancellations SET state='verifying', receipt=NULL")
        with sqlite3.connect(merchant) as db:
            assert db.execute("SELECT status FROM concert_order").fetchone()[0] == ("cancelled" if refundable else "valid")
        monkeypatch.setattr(gym_browser, "cancel_concert_ticket", lambda *args: pytest.fail("Duplicate submission"))
        concert.tick()
        with store.database() as db:
            assert db.execute("SELECT receipt FROM concert_cancellations").fetchone()[0] == row["receipt"]


def test_savings_request_queues_ticket(tmp_path,monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.db"))
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE","1")
    store.initialize()
    with store.database(write=True) as db:
        conversation.respond(db,"Save me money")
        assert db.execute("SELECT state FROM concert_cancellations").fetchone()[0] == "queued"
