import sqlite3

from backend.discovery import gym_recurrence, import_demo_transactions


def test_recurring_fixture_is_scoped_and_idempotent():
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        for _ in range(2):
            import_demo_transactions(db, "demo_user")
        assert len(gym_recurrence(db, "demo_user")) == 3
        assert gym_recurrence(db, "another_user") == []
        db.execute("UPDATE transactions SET amount_cents=6000 WHERE source_id='demo_gym_nov'")
        assert gym_recurrence(db, "demo_user") == []
