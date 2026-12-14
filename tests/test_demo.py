from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from backend import auto_mode, conversation, engine, savings_activity, store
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
    monkeypatch.setenv("RECOUP_DEMO_WAIT", "1")
    monkeypatch.setenv("RECOUP_OPENAI_ENABLED", "0")
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    store.initialize()
    engine.tick(None)
    assert not auto_mode.tick()
    with store.database(write=True) as db:
        gateway.initialize(db)
        dashboard = store.dashboard(db)
        assert dashboard["missions"] == []
        assert dashboard["verified_recovery_cents"] == dashboard["estimated_annual_savings_cents"] == dashboard["pending_opportunities"] == 0
        assert not db.execute("SELECT 1 FROM messages").fetchone()
        assert not db.execute("SELECT 1 FROM traces").fetchone()
        conversation.respond(db, "Don't save me money", route=SimpleNamespace(intent="savings_scan"))
        assert savings_activity.latest(db) is None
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
        ranked = demo.discovery.largest_transactions(rows)
        assert len(sent[0].splitlines()) == 13
        for row in ranked:
            assert f"{row['posted_on']} · {row['merchant']} · " in sent[0]
        assert "save me money" in sent[0]
        assert savings_activity.latest(db) is None
        assert savings_activity.pending_invitation(db) == "accepted"
    old_event = event("Save me money")
    old_event["data"]["object"]["createdAt"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    fresh_event = event("Save me money")
    fresh_event["data"]["object"]["createdAt"] = datetime.now(UTC).isoformat()
    monkeypatch.setattr(gateway.photon_config, "load_config", lambda: CONFIG)
    monkeypatch.setattr(protocol, "send_reply", capture)
    with TestClient(gateway.app) as client:
        body, headers = signed(old_event)
        assert client.post("/webhooks/photon", content=body, headers=headers).status_code == 200
        with store.database() as db:
            assert savings_activity.latest(db) is None
            assert not db.execute("SELECT 1 FROM photon_incoming").fetchone()
        body, headers = signed(fresh_event)
        assert client.post("/webhooks/photon", content=body, headers=headers).status_code == 200
    gateway.deliver_one(CONFIG, send=capture)
    with store.database() as db:
        run = savings_activity.latest(db)
        assert savings_activity.pending_invitation(db) is None
        assert run["channel"] == "photon" and run["savings_cents"] == 24000
        dashboard = store.dashboard(db)
        assert dashboard["pending_opportunities"] == 1
        assert dashboard["estimated_annual_savings_cents"] == dashboard["verified_recovery_cents"] == 0
        assert not db.execute("SELECT 1 FROM approvals").fetchone()


@pytest.mark.parametrize("queue_only", [False, True])
def test_launcher_reuses_gateway_and_sends_one_intro(tmp_path, monkeypatch, capsys, queue_only):
    import io
    import json
    monkeypatch.delenv("RECOUP_DEMO_AUTO_APPROVE", raising=False)
    monkeypatch.setenv("RECOUP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.sqlite3"))
    monkeypatch.setenv("RECOUP_DEMO_WAIT", "1")
    monkeypatch.setenv("RECOUP_DEMO_RECIPIENT", PHONE)
    monkeypatch.setattr(demo.sys, "argv", ["demo.sh", "--queue-intro"] if queue_only else ["demo.sh"])
    monkeypatch.setattr(demo.photon_config, "load_config", lambda: CONFIG)
    monkeypatch.setattr(demo, "verify_recipient", lambda c, p: "sms" if p == PHONE else pytest.fail("wrong recipient"))
    monkeypatch.setattr(demo.openai_chat, "demo_invitation", lambda count: "Your demo transactions\n[[LEDGER]]\nReply save me money.")
    monkeypatch.setattr(demo, "ready", lambda url: True)
    monkeypatch.setattr(demo.LOCAL_HTTP, "open", lambda url, timeout: io.BytesIO(json.dumps(
        {"runtime": gateway.runtime_id(CONFIG), "providers": not queue_only}).encode()))
    store.initialize()
    with store.database(write=True) as db:
        gateway.initialize(db)
    sent = []
    def capture(c, text, key):
        sent.append(text)
        return identifier("msg", 20)
    monkeypatch.setattr(demo.time, "sleep", lambda seconds: gateway.deliver_one(CONFIG, send=capture))
    demo.main()
    if queue_only:
        assert not sent
        assert gateway.deliver_one(CONFIG, send=capture)
        demo.main()
        assert not gateway.deliver_one(CONFIG, send=capture)
    assert len(sent) == 1 and sent[0].startswith("Your demo transactions\n2026-12-06 · Demo Electronics · $1,499.00")
    assert "[[LEDGER]]" not in sent[0]
    assert ("Demo introduction queued" if queue_only else "Photon accepted") in capsys.readouterr().out
    with store.database() as db:
        assert store.demo_auto_approve(db)


def test_offline_intro_is_local_and_once_per_session(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DEMO_WAIT", "1")
    monkeypatch.setenv("RECOUP_PHOTON_ENABLED", "0")
    monkeypatch.setattr(demo.sys, "argv", ["demo.sh", "--queue-intro"])
    monkeypatch.setattr(demo.photon_config, "load_config", lambda: pytest.fail("offline Photon call"))
    monkeypatch.setattr(demo.openai_chat, "demo_invitation", lambda _: pytest.fail("offline OpenAI call"))
    for name in ("first", "restarted"):
        monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / name))
        store.initialize()
        demo.main()
        demo.main()
        with store.database() as db:
            rows = db.execute("SELECT role,content FROM messages").fetchall()
            assert len(rows) == 1 and rows[0]["role"] == "assistant"
            assert "Demo Electronics" in rows[0]["content"] and "save me money" in rows[0]["content"]
            assert store.current(db)["status"] == "waiting"


def test_restart_intro_requires_the_verified_recipient(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "recoup.sqlite3"))
    monkeypatch.setenv("RECOUP_DEMO_WAIT", "1")
    monkeypatch.setenv("RECOUP_DEMO_RECIPIENT", "+12025550101")
    monkeypatch.setattr(demo.sys, "argv", ["demo.sh", "--queue-intro"])
    monkeypatch.setattr(demo.photon_config, "load_config", lambda: CONFIG)
    verify = demo.verify_recipient
    monkeypatch.setattr(demo, "verify_recipient", lambda config, phone: verify(config, phone, records))
    store.initialize()
    with store.database(write=True) as db:
        gateway.initialize(db)
    with pytest.raises(ValueError, match="does not match"):
        demo.main()
    with store.database() as db:
        assert savings_activity.pending_invitation(db) == "unavailable"
        assert db.execute("SELECT COUNT(*) FROM photon_replies").fetchone()[0] == 0


def test_fresh_demo_uses_separate_databases(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DATA_DIR", str(tmp_path))
    existing = tmp_path / "recoup.sqlite3"
    existing.write_text("previous demo")
    first = demo.fresh_demo_environment()
    second = demo.fresh_demo_environment()
    assert first["RECOUP_DEMO_WAIT"] == second["RECOUP_DEMO_WAIT"] == "1"
    assert first["RECOUP_DATA_DIR"] != second["RECOUP_DATA_DIR"]
    assert first["RECOUP_DB_PATH"] != second["RECOUP_DB_PATH"]
    assert first["RECOUP_MERCHANT_DB_PATH"] != second["RECOUP_MERCHANT_DB_PATH"]
    assert existing.read_text() == "previous demo"


def test_incomplete_dashboard_build_can_recover_on_restart(tmp_path):
    from scripts.serve import demo_frontend

    source = tmp_path / "source"
    session = tmp_path / "session"
    session.mkdir()
    (source / ".next/server").mkdir(parents=True)
    (source / ".next/BUILD_ID").write_text("first")
    (source / "public").mkdir()
    for filename in ("package.json", "next.config.mjs"):
        (source / filename).touch()
    with pytest.raises(RuntimeError, match="build"):
        demo_frontend(source, session)
    manifest = ".next/server/preview-props.json"
    (source / manifest).write_text("{}")
    first = demo_frontend(source, session)
    (first / manifest).unlink()
    assert (demo_frontend(source, session) / manifest).is_file()
    (source / ".next/BUILD_ID").write_text("next")
    assert demo_frontend(source, session) != first


def test_dashboard_restart_signals_the_demo_launcher(tmp_path, monkeypatch):
    from backend import api

    signal = tmp_path / "restart.request"
    monkeypatch.setenv("RECOUP_DEMO_RESTART_FILE", str(signal))
    monkeypatch.setenv("RECOUP_DEMO_WAIT", "1")
    dashboard = TestClient(api.app, base_url="http://127.0.0.1")
    endpoint = "/demo/restart"
    headers = {"X-Recoup-Client": "dashboard"}
    assert dashboard.post(endpoint).status_code == 403
    assert not signal.exists()
    assert dashboard.post(endpoint, headers=headers).status_code == 202
    assert dashboard.post(endpoint, headers=headers).status_code == 202
    assert signal.is_file()
    monkeypatch.delenv("RECOUP_DEMO_WAIT")
    assert dashboard.post(endpoint, headers=headers).status_code == 409


def test_fresh_photon_session_queues_intro_after_the_gateway_is_ready(tmp_path, monkeypatch):
    from scripts import serve

    args = SimpleNamespace(photon=True, providers=True)
    env = {"RECOUP_DEMO_WAIT": "1", "RECOUP_DB_PATH": str(tmp_path / "recoup.sqlite3"),
           "RECOUP_OPENAI_ENABLED": "1", "RECOUP_PHOTON_ENABLED": "1"}
    calls = []
    def launch(command, *, cwd, env, stdout, stderr):
        calls.append((command[-1], env["RECOUP_DB_PATH"]))
        return SimpleNamespace(poll=lambda: None)
    def ready(process, url, log):
        if log.name == "photon.log":
            (tmp_path / "restart.request").touch()
            calls.append(("gateway ready", env["RECOUP_DB_PATH"]))
    monkeypatch.setattr(serve.subprocess, "Popen", launch)
    monkeypatch.setattr(serve, "wait_ready", ready)
    monkeypatch.setattr(serve, "stop", lambda process: None)
    monkeypatch.setattr(serve.time, "sleep", lambda seconds: None)
    for invite in (False, True):
        calls.clear()
        serve.run_session(args, [8001, 8000, 3000, 8002], env, tmp_path, tmp_path, invite_on_ready=invite)
        steps = [step for step, path in calls if path == env["RECOUP_DB_PATH"]]
        assert steps[-1:] == (["--queue-intro"] if invite else ["gateway ready"])
        assert steps.count("--queue-intro") == int(invite)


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
            order = db.execute("SELECT id,plan_number FROM move_orders").fetchone()
            code = f"#{order['plan_number']}"
            prompt = db.execute("SELECT content FROM messages ORDER BY id DESC LIMIT 1").fetchone()[0]
            assert f"Approve Move {code}" in prompt and order["id"][:8] not in prompt
        assert plan["checked"] == 31 and plan["status"] == "review"
        assert plan["estimated_old_monthly_avoided_cents"] is None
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
            assert moving.latest(db)["estimated_old_monthly_avoided_cents"] == 16942
            assert [f["stage"] for f in browser_activity.frames(db)] == ["Cancellation Review","Cancellation Receipt"]
        from backend.integrations import openai_chat
        before = len(submissions)
        assert text("How much did I save?").startswith("$169.42/month")
        assert text("How much did I save on electricity?").startswith("$79.43/month")
        assert "Demo Internet" in text("Which services at my old place were actually cancelled?")
        assert "Harbor Streaming" in text("Which subscriptions did I keep?")
        assert "$0.25/kWh" in text("What would electricity cost at the new place in San José?")
        with store.database(write=True) as db:
            turn = openai_chat.ChatRoute(intent="conversation", purchase=None, reply="The confirmed orders cover old internet and electricity.")
            result = conversation.respond(db, "Does that mean the new place is ready?", channel="photon",
                                          photon_identity="fixture", route=turn)
            assert result["content"] == turn.reply
            assert moving.latest(db)["status"] == "old_cancelled"
        assert len(submissions) == before
        text(f"Enroll Move {code}")
        moving.tick()
        with store.database() as db:
            assert moving.latest(db)["status"] == "completed"
            assert len(browser_activity.frames(db)) == 4


def test_demo_auto_approval_verifies_synthetic_workflows(portal, tmp_path, monkeypatch):
    from backend import gym_browser, moving
    from backend.integrations import local_mail
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "demo.sqlite3"))
    monkeypatch.delenv("RECOUP_DEMO_AUTO_APPROVE", raising=False)
    monkeypatch.delenv("RECOUP_DEMO_WAIT", raising=False)
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    store.initialize()
    with store.database(write=True) as db:
        assert store.demo_auto_approve(db)
        gateway.initialize(db)
        conversation.respond(db, "What are my transactions?", channel="photon", photon_identity="fixture")
        assert store.current(db)["status"] == "waiting"
    demo.enqueue(CONFIG, "Demo invitation")
    with portal():
        engine.tick(gym_browser)
        with store.database(write=True) as db:
            assert store.current(db)["status"] == "waiting"
            assert local_mail.state(db, store.USER)["refund"]["status"] == "awaiting_approval"
            conversation.respond(db, "Save me money")
            conversation.respond(db, "Save me money")
            assert db.execute("SELECT count(*) FROM local_mail_approvals").fetchone()[0] == 1
            assert savings_activity.latest(db)["timeline"][0]["sponsor"] == "Photon"
        for _ in range(4):
            engine.tick(gym_browser)
        with store.database(write=True) as db:
            assert store.current(db)["status"] == "completed"
            conversation.respond(db, "I'm moving to a new place", channel="photon", photon_identity="fixture")
            store.set_demo_auto_approve(db, False)
        moving.tick()
        with store.database(write=True) as db:
            assert moving.latest(db)["status"] == "review"
            store.set_demo_auto_approve(db, True)
        moving.tick()
        with store.database(write=True) as db:
            assert moving.latest(db)["status"] == "old_cancelled"
            conversation.respond(db, "San José", channel="photon", photon_identity="fixture")
            assert moving.latest(db)["status"] == "enrollment_queued"
        moving.tick()
        with store.database() as db:
            assert moving.latest(db)["status"] == "completed"


def test_linked_cancellation_skips_manual_review_by_default(tmp_path, monkeypatch):
    from backend import moving
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "whatsapp.sqlite3"))
    monkeypatch.delenv("RECOUP_DEMO_AUTO_APPROVE", raising=False)
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    store.initialize()
    with store.database(write=True) as db:
        conversation.respond(db, "What are my transactions?", channel="photon", photon_identity="fixture")
        assert moving.latest(db) is None
        conversation.respond(db, "Cancel my old home services", channel="photon", photon_identity="fixture")
    moving.tick()
    with store.database() as db:
        plan = moving.latest(db)
        assert plan["channel"] == "photon" and plan["status"] == "queued"
        assert [step["status"] for step in plan["timeline"]] == ["scanning", "queued"]
        assert store.current(db)["status"] == "waiting"


def test_signed_whatsapp_request_through_verified_merchant_and_reply(portal, tmp_path, monkeypatch):
    import threading
    import sqlite3
    import time
    from backend import api

    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "mission.sqlite3"))
    monkeypatch.delenv("RECOUP_DEMO_AUTO_APPROVE", raising=False)
    monkeypatch.setenv("RECOUP_OPENAI_ENABLED", "0")
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    monkeypatch.setattr(gateway.photon_config, "load_config", lambda: CONFIG)
    outbound = []
    reading, release = threading.Event(), threading.Event()

    def route(content, channel, *, binding=None):
        reading.set()
        assert release.wait(6)
        return SimpleNamespace(intent="moving", _request_model="test-model", _request_ms=7)

    monkeypatch.setattr(conversation, "route_message", route)

    def capture(config, content, key):
        outbound.append(content)
        return identifier("msg", 50 + len(outbound))

    monkeypatch.setattr(protocol, "send_reply", capture)
    payload = event("Cancel my old home services")
    payload["source"] = "whatsapp.photon"
    message = payload["data"]["object"]
    for entity in (message, message["sentBy"], message["receivedBy"], message["space"]):
        entity["platform"] = "whatsapp"

    with portal() as merchant_db, TestClient(api.app, base_url="http://127.0.0.1") as dashboard, TestClient(gateway.app) as ingress:
        message["createdAt"] = datetime.now(UTC).isoformat()
        raw, headers = signed(payload)
        for _ in range(2):
            assert ingress.post("/webhooks/photon", content=raw, headers=headers).status_code == 200

        try:
            assert reading.wait(5)
            feed = dashboard.get("/dashboard").json()["board_requests"]
            assert len(feed) == 1
            entry = feed[0]
            assert (entry["platform"], entry["state"], entry["content"]) == ("whatsapp", "routing", "Cancel my old home services")
            log_url = f"/board/requests/{entry['id']}"
            assert dashboard.get(log_url).json()["move"] is None
        finally:
            release.set()
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            snapshot = dashboard.get("/dashboard").json()
            plan = snapshot["move_plan"]
            with store.database() as db:
                pending = db.execute("SELECT count(*) FROM photon_replies WHERE state!='accepted'").fetchone()[0]
            if plan and plan["status"] == "old_cancelled" and pending == 0:
                break
            time.sleep(0.1)
        else:
            pytest.fail(f"Move did not finish: state={plan and plan['status']}, pending replies={pending}")

        assert snapshot["demo_auto_approve"] and plan["channel"] == "photon"
        assert [step["status"] for step in plan["timeline"]] == ["scanning", "queued", "executing", "old_cancelled"]
        assert [frame["stage"] for frame in snapshot["cancellation_frames"]] == ["Cancellation Review", "Cancellation Receipt"]
        assert any("confirmed" in text and "end orders" in text for text in outbound)
        audit = dashboard.get(log_url).json()
        assert audit["photon_inbound_verified"] is True
        assert audit["delivery"] == "accepted" and audit["move"]["status"] == "old_cancelled"
        ops = {op["title"]:op for op in audit["operations"]}
        assert "POST /v1/responses" in ops["Route Message"]["detail"] and "moving" in ops["Route Message"]["detail"]
        assert len(ops["Scan Transactions"]["ledger"]) == plan["checked"] == 31
        assert set(ops["Scan Transactions"]["ledger"][0]) == {"merchant","posted_on","amount_cents","currency","result"}
        assert "HTTP 200" in ops["Submit Merchant Order"]["detail"]
        assert ops["Verify Merchant Record"]["provider"] == "Independent Chromium"
        assert ops["Merchant Session"]["duration_ms"] > 0 and not ops["Merchant Session"]["traced"]
        with sqlite3.connect(merchant_db) as db:
            assert db.execute("SELECT service,action FROM move_changes ORDER BY service").fetchall() == [
                ("electricity", "end"), ("internet", "end")]


def test_worker_measurements_create_metadata_only_spans(monkeypatch):
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from backend.integrations import scan_tracing

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(trace, "get_tracer", provider.get_tracer)
    monkeypatch.setattr(scan_tracing, "_sdk", object())
    try:
        with scan_tracing.measure("move.verify_order") as measurement:
            pass
        span, = exporter.get_finished_spans()
        assert measurement.traced and measurement.ms >= 0
        assert span.name == "recoup.move.verify_order" and not span.attributes
    finally:
        provider.shutdown()


@pytest.mark.parametrize("platform", ["whatsapp", "whatsapp_business", "sms"])
def test_requested_scan_milestones(tmp_path, monkeypatch, platform):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "scan.sqlite3"))
    monkeypatch.setenv("RECOUP_OPENAI_ENABLED", "0")
    monkeypatch.setenv("RECOUP_PROVIDERS", "1")
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE", "1")
    store.initialize()
    with store.database(write=True) as db:
        gateway.initialize(db)
    sent = []

    def capture(config, content, key):
        sent.append(content)
        return identifier("msg", len(sent))

    inbound = dict(event_id="evt", message_id="msg", platform=platform, content="Save me money")
    gateway.receive(CONFIG, inbound)
    assert gateway.deliver_one(CONFIG, send=capture)
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    assert auto_mode.tick()
    with store.database(write=True) as db:
        run = savings_activity.latest(db)
        assert run["savings_cents"] == 24000
        savings_activity.notify_scan_complete(db, run["id"])
    gateway.receive(CONFIG, inbound)
    while gateway.deliver_one(CONFIG, send=capture):
        pass
    if platform.startswith("whatsapp"):
        assert len(sent) == 3
        assert "I checked 29 transactions" in sent[1]
        assert "scan is complete" in sent[2] and "$240.00" in sent[2]
    else:
        assert len(sent) == 1


def test_named_internet_cancellation_without_move_or_replacement(portal, tmp_path, monkeypatch):
    from backend import moving
    from backend.integrations.openai_chat import ChatRoute
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "named.db"))
    monkeypatch.setenv("RECOUP_PROVIDERS", "0")
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE", "1")
    store.initialize()
    def say(text, intent="conversation"):
        route = ChatRoute(intent=intent, purchase=None, reply="I can look up your bills.")
        with store.database(write=True) as db:
            return conversation.respond(db, text, route=route)["content"]
    with portal() as merchant:
        assert "switch" in say("Switch my internet", "move_enrollment")
        say("What would it cost to cancel my internet?", "moving")
        with store.database() as db:
            assert moving.latest(db) is None
        assert "check your bills" in say("Cancel my internet")
        assert "already checking" in say("Can you cancel my internet?")
        moving.tick()
        moving.tick()
        with store.database() as db:
            plan = moving.latest(db)
            assert plan["status"] == "old_cancelled" and plan["city"] is None
            assert plan["estimated_old_monthly_avoided_cents"] == 8999
            assert [service["kind"] for service in plan["services"]] == ["internet"]
        assert "already confirmed" in say("Cancel my internet")
        import sqlite3
        with sqlite3.connect(merchant) as db:
            assert db.execute("SELECT service,action FROM move_changes").fetchall() == [("internet","end")]
        say("Cancel my electricity")
        moving.tick()
        moving.tick()
        with sqlite3.connect(merchant) as db:
            assert sorted(db.execute("SELECT service,action FROM move_changes")) == [("electricity","end"),("internet","end")]
