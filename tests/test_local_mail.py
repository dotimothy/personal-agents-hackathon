import sqlite3
from contextlib import contextmanager

import pytest

from backend.integrations import local_mail as mail

USER = "demo_user"


@contextmanager
def transaction(path):
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    finally:
        conn.close()


def test_receipt_restarts_and_promised_adjustment(tmp_path):
    path = tmp_path / "mail.sqlite3"
    with transaction(path) as db:
        mail.initialize(db, USER)
        mail.initialize(db, USER)
        assert not mail.process_pending(db, USER)
        start = mail.state(db, USER)
        assert start["provider"] == "local_mail" and start["simulation"]
        assert start["refund"]["potential_recovery_cents"] == 20000
        assert start["refund"]["verified_recovery_cents"] == 0
        assert len(start["messages"]) == 1
        assert start["refund"]["receipt_reference"] in start["messages"][0]["body"]
        sent = mail.send_request(db, USER, start["refund"]["revision"])
        assert sent["refund"]["status"] == "awaiting_merchant"
        assert sent["messages"][-1]["recipient"] == mail.DESTINATION
        with pytest.raises(mail.Conflict):
            mail.send_request(db, USER, start["refund"]["revision"])
    with transaction(path) as db:
        mail.initialize(db, USER)
        assert mail.process_pending(db, USER)
        assert not mail.process_pending(db, USER)
    with transaction(path) as db:
        mail.initialize(db, USER)
        assert not mail.process_pending(db, USER)
        end = mail.state(db, USER)
        assert end["refund"]["status"] == "merchant_promised"
        assert end["refund"]["revision"] == 3
        assert end["refund"]["verified_recovery_cents"] == 0
        assert [m["direction"] for m in end["messages"]] == ["inbound", "outbound", "inbound"]
        assert len({m["id"] for m in end["messages"]}) == 3
        approval = db.execute("SELECT * FROM local_mail_approvals").fetchone()
        assert (approval["approved_revision"], approval["recipient"], approval["max_fee_cents"]) == (1, mail.DESTINATION, 0)
        assert approval["action"] == "send_price_adjustment_request"


def test_stale_or_changed_terms_do_not_send(tmp_path):
    with transaction(tmp_path / "case.sqlite3") as db:
        mail.initialize(db, USER)
        for revision in (0, 2, True, None):
            with pytest.raises(mail.Conflict):
                mail.send_request(db, USER, revision)
        db.execute("UPDATE local_mail_cases SET max_fee_cents=500 WHERE user_id=?", (USER,))
        with pytest.raises(mail.Conflict):
            mail.send_request(db, USER, 1)
        assert len(mail.state(db, USER)["messages"]) == 1
        assert not mail.process_pending(db, USER)
        assert db.execute("SELECT COUNT(*) FROM local_mail_approvals").fetchone()[0] == 0


def test_other_user_cannot_receive_or_change_case(tmp_path):
    with transaction(tmp_path / "users.sqlite3") as db:
        mail.initialize(db, USER)
        with pytest.raises(mail.Conflict):
            mail.send_request(db, "uninitialized_user", 1)
        mail.initialize(db, "second_demo")
        mail.send_request(db, USER, 1)
        assert not mail.process_pending(db, "second_demo")
        assert len(mail.state(db, "second_demo")["messages"]) == 1
        assert len(mail.state(db, USER)["messages"]) == 2


def test_interrupted_transaction_can_be_retried(tmp_path):
    path = tmp_path / "rollback.sqlite3"
    with transaction(path) as db:
        mail.initialize(db, USER)
    with transaction(path) as db:
        mail.send_request(db, USER, 1)
        db.rollback()
    with transaction(path) as db:
        assert len(mail.send_request(db, USER, 1)["messages"]) == 2
        assert mail.process_pending(db, USER)
        db.rollback()
    with transaction(path) as db:
        assert mail.state(db, USER)["refund"]["status"] == "awaiting_approval"
        assert not mail.process_pending(db, USER)
