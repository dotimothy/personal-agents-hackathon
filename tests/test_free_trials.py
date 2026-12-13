import sqlite3

from backend import browser_activity, free_trials, store


def test_trials_use_merchant_confirmation_and_record_browser(portal, tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path/"demo.db"))
    monkeypatch.setenv("RECOUP_PROVIDERS","0")
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE","1")
    monkeypatch.delenv("RECOUP_DEMO_WAIT",raising=False)
    store.initialize()
    with portal() as merchant:
        with store.database(write=True) as db:
            db.execute("UPDATE free_trials SET ends_on='2026-12-25' WHERE source_id='trial_audio'")
        free_trials.tick()
        free_trials.tick()
        with store.database() as db:
            first, later = free_trials.snapshot(db)
            assert first["state"] == "cancelled" and first["receipt"]
            assert later["state"] == "active"
            session = browser_activity.latest_session(db)
            assert session["provider"] == "Local Chromium" and not session["active"]
            assert len(session["frames"]) >= 2
            assert store.dashboard(db)["verified_recovery_cents"] == 0
        with sqlite3.connect(merchant) as db:
            assert db.execute("SELECT status FROM trial_accounts WHERE source_id='trial_canvas'").fetchone()[0] == "cancelled"
        # Reconciliation after a crash can verify an already accepted cancellation without another submit.
        with store.database(write=True) as db:
            db.execute("UPDATE free_trials SET state='verifying',receipt=NULL WHERE source_id='trial_canvas'")
        monkeypatch.setattr(free_trials.gym_browser,"cancel_trial",lambda *a: (_ for _ in ()).throw(AssertionError("duplicate submission")))
        free_trials.tick()
        with store.database() as db:
            assert free_trials.snapshot(db)[0]["receipt"] == first["receipt"]


def test_changed_trial_fee_pauses_without_cancelling(portal, tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path/"demo.db"))
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE","1")
    monkeypatch.setenv("RECOUP_PROVIDERS","0")
    monkeypatch.delenv("RECOUP_DEMO_WAIT",raising=False)
    store.initialize()
    with portal() as merchant:
        with sqlite3.connect(merchant) as db:
            db.execute("UPDATE trial_accounts SET fee_cents=100 WHERE source_id='trial_canvas'")
        free_trials.tick()
        with store.database() as db:
            assert free_trials.snapshot(db)[0]["state"] == "paused"
        with sqlite3.connect(merchant) as db:
            assert db.execute("SELECT status FROM trial_accounts WHERE source_id='trial_canvas'").fetchone()[0] == "active"
