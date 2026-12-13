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
        assert db.execute("SELECT COUNT(*) FROM auto_notified_deals").fetchone()[0] == 2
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


def test_scan_notifications_reach_only_the_linked_photon_outbox(gym, monkeypatch):
    from backend.integrations import photon_config, photon_gateway
    config = photon_config.PhotonConfig("test", "project", "peer", "agent", "space", "secret")
    binding = photon_gateway.identity(config)
    monkeypatch.setenv("RECOUP_PHOTON_ENABLED", "1")
    monkeypatch.setenv("RECOUP_PHOTON_BINDING", binding)
    configure(True, False)
    assert auto_mode.tick()
    with store.database() as db:
        overview = auto_mode.overview(db)
        assert overview["photon"] == "Last notification pending"
        assert {s["merchant"] for s in overview["subscriptions"]} == {
            "Harbor Streaming", "Cedar Cloud Storage", "Demo Internet", "Demo Fitness"}
    delivered = []
    def send(config, content, key):
        delivered.append((content, key))
        return "synthetic"
    while photon_gateway.deliver_one(config, send):
        pass
    assert len(delivered) == 2 and len({key for _, key in delivered}) == 2
    with store.database(write=True) as db:
        assert auto_mode.overview(db)["photon"] == "Last notification accepted"
        db.execute("UPDATE auto_settings SET next_scan_at=?", (store.now(),))
    assert auto_mode.tick()
    assert not photon_gateway.deliver_one(config, send)


def test_missing_billed_charge_excludes_internet_offer(gym):
    with store.database(write=True) as db:
        db.execute("DELETE FROM transactions WHERE source_id='demo_internet_dec'")
    configure(True, False)
    assert auto_mode.tick()
    assert not settings()["deals"]
    with store.database() as db:
        assert "Demo Internet" not in auto_mode.overview(db)["latest_notice"]


def test_notte_scrape_reads_offer_and_failure_uses_local_catalog(monkeypatch):
    import io
    from urllib import request
    from backend import gym_browser
    offer = json.loads(deal_scan.FIXTURE.read_text())["internet"]["offer"]
    monkeypatch.setenv("RECOUP_PROVIDERS", "1")
    monkeypatch.setenv("RECOUP_OFFER_URL", "https://demo.invalid/offers/internet")
    monkeypatch.setenv("NOTTE_API_KEY", "synthetic")
    def respond(req, timeout):
        assert req.full_url == "https://api.notte.cc/scrape"
        assert json.loads(req.data)["url"] == "https://demo.invalid/offers/internet"
        return io.BytesIO(json.dumps({"markdown": "```json\n" + json.dumps(offer) + "\n```"}).encode())
    monkeypatch.setattr(request, "urlopen", respond)
    assert gym_browser.read_catalog_offer() == (offer, "Read public offer with Notte")
    monkeypatch.setattr(request, "urlopen", lambda *a, **kw: io.BytesIO(b"invalid"))
    assert gym_browser.read_catalog_offer() == (None, "Notte unavailable · local offer catalog")


def test_one_time_provider_check_records_results_without_enabling_auto(gym, monkeypatch):
    from backend import conversation, savings_activity, transaction_activity
    from backend.integrations import smol_scan
    monkeypatch.setenv("RECOUP_PROVIDERS", "1")
    called = []
    def states(db):
        return {step["sponsor"]: step["status"] for step in savings_activity.latest(db)["steps"]}

    def guest(rows, day):
        with store.database() as db:
            assert states(db)["smol Machines"] == "running"
        called.append("smol")
        from backend.discovery import monthly_payments
        return monthly_payments(rows, day), "Recurring Payments Checked In smol"
    monkeypatch.setattr(smol_scan, "analyze", guest)
    def read_offer():
        with store.database() as db:
            assert states(db)["smol Machines"] == "used"
            assert states(db)["Notte"] == "running"
            activity = transaction_activity.snapshot(db, savings_activity.latest(db), None)
            assert activity["overview"] == "Comparing Internet Offers"
            assert [item["source_id"] for item in activity["items"] if item["state"] == "working"] == ["demo_internet_dec"]
        return json.loads(deal_scan.FIXTURE.read_text())["internet"]["offer"], "Read public offer with Notte"

    monkeypatch.setattr(auto_mode.gym_browser, "read_catalog_offer", read_offer)
    with store.database(write=True) as db:
        conversation.respond(db, "Save me money")
        conversation.respond(db, "Save me money")
    assert auto_mode.tick()
    assert not auto_mode.tick()
    with store.database() as db:
        run = savings_activity.latest(db)
        assert run["channel"] == "web" and run["finished_at"] and run["savings_cents"] == 24000
        assert all(item["source_id"] != "demo_internet_dec"
                   for item in transaction_activity.snapshot(db, run, None)["items"])
        assert states(db) == {"OpenAI": "local", "Photon": "skipped", "Notte": "used",
                              "smol Machines": "used", "TraceRoot": "local"}
        details = {item["sponsor"]: item["detail"] for item in run["steps"]}
        assert "ledger entries" in details["smol Machines"]
        assert "27–32 days apart" in details["smol Machines"]
        assert "Demo Internet ($89.99/month)" in details["smol Machines"]
        assert "$69.99/month, including taxes and fees" in details["Notte"]
        assert "$0.00 in switching costs" in details["Notte"]
        assert db.execute("SELECT count(*) FROM savings_runs").fetchone()[0] == 1
        result = auto_mode.overview(db)
        assert result["smol"] == "Recurring Payments Checked In smol"
        assert result["notte"] == "Read public offer with Notte"
        assert result["subscriptions"] and "$240.00" in result["latest_notice"]
        assert not result["enabled"]
        assert store.current(db)["status"] == "awaiting_approval"
    assert called == ["smol"] and gym.writes == 0
