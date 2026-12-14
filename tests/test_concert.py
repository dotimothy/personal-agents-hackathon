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
            assert store.dashboard(db)["verified_recovery_cents"] == (12500 if refundable else 0)
            if refundable:
                assert "$125.00 demo refund posted" in concert.status(db)
                db.execute("UPDATE concert_cancellations SET state='verifying', receipt=NULL")
        with sqlite3.connect(merchant) as db:
            assert db.execute("SELECT status FROM concert_order").fetchone()[0] == ("cancelled" if refundable else "valid")
        monkeypatch.setattr(gym_browser, "cancel_concert_ticket", lambda *args: pytest.fail("Duplicate submission"))
        concert.tick()
        with store.database() as db:
            assert db.execute("SELECT receipt FROM concert_cancellations").fetchone()[0] == row["receipt"]


def test_savings_request_keeps_ticket_until_followup(tmp_path,monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.db"))
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE","1")
    store.initialize()
    with store.database(write=True) as db:
        result = conversation.respond(db,"Save me money",channel="photon",photon_identity="one")
        assert result["content"].endswith(concert.ATTENDANCE_QUESTION)
        assert not db.execute("SELECT 1 FROM concert_cancellations").fetchone()
        def say(text, identity):
            return conversation.respond(db,text,channel="photon",photon_identity=identity)["content"]
        assert say("I can't go anymore", "other") == concert.WHICH_EVENT
        assert not db.execute("SELECT 1 FROM concert_cancellations").fetchone()
        say("I can’t go anymore", "one")
        row = db.execute("SELECT state,binding FROM concert_cancellations").fetchone()
        assert tuple(row) == ("requested","one")


def test_named_attendance_statement_and_legacy_queue(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.db"))
    store.initialize()
    with store.database(write=True) as db:
        db.execute("INSERT INTO concert_cancellations VALUES(?,NULL,12500,'queued',NULL)",(concert.SOURCE,))
    concert.tick()
    with store.database(write=True) as db:
        for text in ("What if I can’t go to John Summit?", "I can go to John Summit",
                     "I can’t go to John Summit but don’t cancel my ticket"):
            conversation.respond(db,text)
            assert db.execute("SELECT state FROM concert_cancellations").fetchone()[0] == "queued"
        conversation.respond(db,"I can't go to the John Summit concert anymore.")
        assert db.execute("SELECT state FROM concert_cancellations").fetchone()[0] == "requested"


def test_existing_pending_ticket_credit_reconciles_once(portal, tmp_path, monkeypatch):
    from mock_merchants import ticket

    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "pending.db"))
    store.initialize()
    with portal() as merchant:
        with sqlite3.connect(merchant) as db:
            db.execute("UPDATE concert_order SET status='cancelled',receipt='existing-receipt'")
        with store.database(write=True) as db:
            db.execute("INSERT INTO concert_cancellations VALUES(?,NULL,12500,'cancelled','existing-receipt')",
                       (concert.SOURCE,))
        concert.tick()
        with store.database() as db:
            assert store.dashboard(db)["verified_recovery_cents"] == 0
        with sqlite3.connect(merchant) as db:
            ticket.initialize(db)
            ticket.initialize(db)
            assert db.execute("SELECT COUNT(*) FROM concert_credits").fetchone()[0] == 1
        concert.tick()
        concert.tick()
        with store.database() as db:
            assert store.dashboard(db)["verified_recovery_cents"] == 12500
            assert db.execute("SELECT COUNT(*) FROM events WHERE type='ticket.refunded'").fetchone()[0] == 1
