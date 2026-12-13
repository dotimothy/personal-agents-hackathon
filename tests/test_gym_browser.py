"""Exercise the synthetic merchant with real Chromium and isolated SQLite state."""

import sqlite3

import pytest

from backend.gym_browser import TermsChanged, cancel_membership, merchant_page, read_membership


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
