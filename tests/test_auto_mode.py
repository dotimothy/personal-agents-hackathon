import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend import auto_mode, deal_scan, engine, store


class Gym:
    def __init__(self):
        self.member = dict(status="active", monthly_price_cents=5000, fee_cents=0,
                           effective_date="2027-01-01", confirmation_reference=None)
        self.writes = 0
        self.on_read = None

    def read_membership(self):
        if self.on_read:
            self.on_read()
        return self.member.copy()

    def cancel_membership(self, *, expected_terms):
        assert expected_terms == engine.terms(engine.read(self))
        self.writes += 1
        self.member.update(status="cancelled", confirmation_reference="demo-complete")


@pytest.fixture
def gym(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "demo.sqlite3"))
    fixture = tmp_path / "usage.json"
    fixture.write_bytes(deal_scan.FIXTURE.read_bytes())
    monkeypatch.setattr(deal_scan, "FIXTURE", fixture)
    store.initialize()
    gym = Gym()
    engine.tick(gym)
    return gym


def settings():
    with store.database() as db:
        return auto_mode.state(db)


def configure(enabled, allow):
    with store.database(write=True) as db:
        return auto_mode.configure(db, dict(enabled=enabled, allow_gym_cancel=allow,
            revision=auto_mode.state(db)["revision"], mission_revision=store.current(db)["revision"]))


def status():
    with store.database() as db:
        return store.current(db)["status"]


def test_scan_only_concurrency_and_restart(gym):
    assert settings()["enabled"] is False
    assert not auto_mode.tick()
    configure(True, False)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(lambda _: auto_mode.tick(), range(4))) == 1
    assert settings()["deals"][0]["estimated_annual_savings_cents"] == 24000
    assert status() == "awaiting_approval" and gym.writes == 0
    due = settings()["next_scan_at"]
    store.initialize()
    assert settings()["next_scan_at"] == due and not auto_mode.tick()
    with store.database(write=True) as db:
        db.execute("UPDATE auto_settings SET next_scan_at=?", (store.now(),))
    auto_mode.tick()
    with store.database() as db:
        assert db.execute("SELECT COUNT(*) FROM auto_notified_deals").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM messages WHERE content LIKE '%Demo Internet%'").fetchone()[0] == 1
        assert store.dashboard(db)["estimated_annual_savings_cents"] == 0


def test_scope_is_bound_to_review_and_independent_verification(gym):
    with store.database(write=True) as db:
        with pytest.raises(engine.Conflict):
            auto_mode.configure(db, dict(enabled=True, allow_gym_cancel=True, revision=1))
        with pytest.raises(engine.Conflict):
            auto_mode.configure(db, dict(enabled=True, allow_gym_cancel=True, revision=77, mission_revision=1))
    armed = configure(True, True)
    assert armed["scope"]["monthly_price_cents"] == 5000
    assert armed["scope"]["account"] == store.ACCOUNT
    auto_mode.tick()
    assert status() == "queued" and gym.writes == 0
    engine.tick(gym)
    assert status() == "verifying"
    with store.database() as db:
        assert store.dashboard(db)["estimated_annual_savings_cents"] == 0
    engine.tick(gym)
    assert status() == "completed" and gym.writes == 1
    with store.database() as db:
        assert store.dashboard(db)["estimated_annual_savings_cents"] == 60000
        assert db.execute("SELECT COUNT(*) FROM auto_approvals").fetchone()[0] == 1


def test_revocation_during_membership_read(gym):
    configure(True, True)
    auto_mode.tick()
    gym.on_read = lambda: configure(False, False)
    engine.tick(gym)
    assert status() == "awaiting_approval" and gym.writes == 0
    assert not settings()["enabled"] and settings()["scope"] is None


@pytest.mark.parametrize("condition", ["fee", "monthly_price", "effective_date", "expired", "missing_coverage", "recent_visit", "stale"])
def test_submission_rechecks_every_condition(gym, condition):
    configure(True, True)
    auto_mode.tick()
    if condition == "fee":
        gym.member["fee_cents"] = 1
    elif condition == "monthly_price":
        gym.member["monthly_price_cents"] = 4999
    elif condition == "effective_date":
        gym.member["effective_date"] = "2027-02-01"
    elif condition == "expired":
        with store.database(write=True) as db:
            db.execute("UPDATE auto_permissions SET expires_at='2000-01-01T00:00:00+00:00'")
    else:
        fixture = json.loads(deal_scan.FIXTURE.read_text())
        field, value = {"missing_coverage": ("complete", False), "recent_visit": ("visits", ["2026-12-10"]),
                        "stale": ("exported_on", "2026-12-11")}[condition]
        fixture["attendance"][field] = value
        deal_scan.FIXTURE.write_text(json.dumps(fixture))
    engine.tick(gym)
    assert status() == "paused" and gym.writes == 0
    engine.tick(gym)
    assert gym.writes == 0


def test_explicit_rejection_is_terminal(gym):
    configure(True, True)
    with store.database(write=True) as db:
        engine.decide(db, store.current(db)["revision"], False)
    auto_mode.tick()
    assert status() == "rejected" and gym.writes == 0


def test_disable_during_submission_keeps_verification(gym):
    configure(True, True)
    auto_mode.tick()
    cancel = gym.cancel_membership

    def revoke_then_finish(*, expected_terms):
        assert status() == "executing"
        assert settings()["scope"] is None
        assert not configure(False, False)["enabled"]
        cancel(expected_terms=expected_terms)

    gym.cancel_membership = revoke_then_finish
    engine.tick(gym)
    engine.tick(gym)
    assert status() == "completed" and gym.writes == 1
    assert settings()["allow_gym_cancel"] is False
