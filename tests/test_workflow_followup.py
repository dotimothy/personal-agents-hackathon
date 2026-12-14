from backend import concert, conversation, discovery, store, workflow_followup


def test_idle_asks_once_after_last_task(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "followup.db"))
    monkeypatch.setenv("RECOUP_DEMO_AUTO_APPROVE","1")
    monkeypatch.setenv("RECOUP_DEMO_WAIT","1")
    store.initialize()
    with store.database(write=True) as db:
        conversation.respond(db,"Cancel my John Summit ticket", channel="photon",photon_identity="linked")
        workflow_followup.notify_if_idle(db)
        assert not db.execute("SELECT 1 FROM messages WHERE content=?",(workflow_followup.QUESTION,)).fetchone()
        db.execute("UPDATE concert_cancellations SET state='cancelled',receipt='TEST'")
        db.execute("INSERT INTO photon_replies(binding,event_id,message_id,state) VALUES('linked','result','result','pending')")
        workflow_followup.notify_if_idle(db)
        assert not db.execute("SELECT 1 FROM messages WHERE content=?",(workflow_followup.QUESTION,)).fetchone()
        db.execute("UPDATE photon_replies SET state='accepted'")
        workflow_followup.notify_if_idle(db)
        workflow_followup.notify_if_idle(db)
        assert db.execute("SELECT COUNT(*) FROM messages WHERE content=?",(workflow_followup.QUESTION,)).fetchone()[0] == 1
        assert db.execute("SELECT binding FROM photon_replies WHERE message_id LIKE 'workflow-idle:%'").fetchone()[0] == "linked"


def test_chat_lists_ten_largest_charges(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOUP_DB_PATH", str(tmp_path / "ledger.db"))
    store.initialize()
    with store.database(write=True) as db:
        reply = conversation.respond(db,"What are my transactions?")["content"]
        lines = [line for line in reply.splitlines() if " · " in line]
        rows = list(discovery.transactions(db,store.USER))
        expected = sorted((r["amount_cents"] for r in rows),reverse=True)[:10]
        assert len(lines)==10
        assert [line.split(" · ")[-1] for line in lines] == [f"${c/100:,.2f}" for c in expected]
        assert "John Summit" in lines[1]
