from fastapi.testclient import TestClient
import pytest

from backend import savings_activity, store
from backend.integrations import photon_gateway as gateway, photon_protocol as protocol
from scripts import demo
from test_photon_protocol import CONFIG, event, identifier, signed

PHONE = "+12025550100"


def records(config, path):
    if "/participants/" in path:
        return dict(id=config.peer_id, projectId=config.project_id, kind="human", platform="sms", handle=PHONE)
    return dict(id=config.space_id, projectId=config.project_id, kind="direct", platform="sms",
                participantIds=[config.agent_id, config.peer_id])


def test_demo_requires_exact_verified_recipient():
    assert demo.verify_recipient(CONFIG, PHONE, records) == "sms"
    with pytest.raises(ValueError, match="does not match"):
        demo.verify_recipient(CONFIG, "+12025550101", records)


def test_invitation_then_signed_reply_starts_run(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "demo.db"))
    monkeypatch.setenv("RECOUP_OPENAI_ENABLED", "0")
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    store.initialize()
    with store.database(write=True) as db:
        gateway.initialize(db)
    with store.database() as db:
        message = demo.transaction_message(list(demo.discovery.transactions(db, store.USER)))
    key = demo.enqueue(CONFIG, message)
    assert demo.enqueue(CONFIG, message) == key
    with store.database() as db:
        assert savings_activity.pending_invitation(db) == "pending"
    sent = []
    def capture(config, text, key):
        sent.append(text)
        return identifier("msg", len(sent))
    assert gateway.deliver_one(CONFIG, send=capture)
    with store.database() as db:
        rows = db.execute("SELECT * FROM transactions WHERE user_id=?", (store.USER,)).fetchall()
        assert len(sent[0].splitlines()) == len(rows) + 3
        for row in rows:
            assert f"{row['posted_on']} · {row['merchant']} · " in sent[0]
        assert "save me money" in sent[0]
        assert savings_activity.latest(db) is None
        assert savings_activity.pending_invitation(db) == "accepted"
    body, headers = signed(event("Save me money"))
    monkeypatch.setattr(gateway.photon_config, "load_config", lambda: CONFIG)
    monkeypatch.setattr(protocol, "send_reply", capture)
    with TestClient(gateway.app) as client:
        assert client.post("/webhooks/photon", content=body, headers=headers).status_code == 200
    gateway.deliver_one(CONFIG, send=capture)
    with store.database() as db:
        run = savings_activity.latest(db)
        assert savings_activity.pending_invitation(db) is None
        assert run["channel"] == "photon" and run["savings_cents"] == 24000
        assert not db.execute("SELECT 1 FROM approvals").fetchone()


def test_launcher_reuses_gateway_and_waits_for_captured_send(tmp_path, monkeypatch, capsys):
    import io
    import json
    monkeypatch.setenv("RECOUP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.sqlite3"))
    monkeypatch.setenv("RECOUP_DEMO_RECIPIENT", PHONE)
    monkeypatch.setattr(demo.sys, "argv", ["demo.sh"])
    monkeypatch.setattr(demo.photon_config, "load_config", lambda: CONFIG)
    monkeypatch.setattr(demo, "verify_recipient", lambda c, p: "sms" if p == PHONE else pytest.fail("wrong recipient"))
    monkeypatch.setattr(demo.openai_chat, "demo_invitation", lambda count: "Your demo transactions\n[[LEDGER]]\nReply save me money.")
    monkeypatch.setattr(demo, "ready", lambda url: True)
    monkeypatch.setattr(demo.LOCAL_HTTP, "open", lambda url, timeout: io.BytesIO(json.dumps(
        {"runtime": gateway.runtime_id(CONFIG), "providers": True}).encode()))
    store.initialize()
    with store.database(write=True) as db:
        gateway.initialize(db)
    sent = []
    def capture(c, text, key):
        sent.append(text)
        return identifier("msg", 20)
    monkeypatch.setattr(demo.time, "sleep", lambda seconds: gateway.deliver_one(CONFIG, send=capture))
    demo.main()
    assert len(sent) == 1 and sent[0].startswith("Your demo transactions\n2026-12-13")
    assert "[[LEDGER]]" not in sent[0]
    assert "Photon accepted" in capsys.readouterr().out


def test_move_cancels_before_separate_enrollment_and_verifies(portal, tmp_path, monkeypatch):
    from backend import moving, conversation, browser_activity
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "move.sqlite3"))
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    store.initialize()
    def text(message, sender="fixture"):
        with store.database(write=True) as db:
            return conversation.respond(db, message, channel="photon", photon_identity=sender)["content"]
    with portal():
        text("I’m moving to San José")
        moving.tick()
        with store.database() as db:
            plan = moving.latest(db)
            code = db.execute("SELECT substr(id,1,8) FROM move_orders").fetchone()[0]
        assert plan["checked"] == 29 and plan["status"] == "review"
        assert {"Demo Internet", "River City Electric"} == {
            s["merchant"] for s in plan["services"] if s["kind"] in {"internet","electricity"}}
        assert "no matching" in text(f"Approve Move {code}", "other")
        text(f"Enroll Move {code}")
        with store.database() as db:
            assert moving.latest(db)["status"] == "review"
        text(f"Approve Move {code}")
        schedule = moving.gym_browser.schedule_move
        submissions = []
        def interrupted(order, capture):
            submissions.append(order["action"])
            schedule(order, capture)
            raise KeyboardInterrupt
        with monkeypatch.context() as patch:
            patch.setattr(moving.gym_browser, "schedule_move", interrupted)
            with pytest.raises(KeyboardInterrupt):
                moving.tick()
            store.initialize()
            moving.tick()
        assert submissions == ["end"]
        with store.database() as db:
            assert moving.latest(db)["status"] == "old_cancelled"
            assert [f["stage"] for f in browser_activity.frames(db)] == ["Cancellation Review","Cancellation Receipt"]
        text(f"Enroll Move {code}")
        moving.tick()
        with store.database() as db:
            assert moving.latest(db)["status"] == "completed"
            assert len(browser_activity.frames(db)) == 4
