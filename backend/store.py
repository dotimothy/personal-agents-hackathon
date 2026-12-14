"""One local demo account, with mission transitions and events committed together."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from backend import rewards
from backend.integrations import local_mail
from backend.discovery import gym_recurrence, import_demo_transactions

MISSION = "gym_cancellation"
USER = "demo_user"
ACCOUNT = "demo_fitness_membership"

# Progress counts completed milestones: discovery, research, consent, submission, verification.
STATES = {
    "waiting": (0, "Waiting For A Savings Request", "idle"),
    "discovered": (20, "Check Membership Terms", "idle"),
    "researching": (20, "Reading Membership Terms", "investigating"),
    "awaiting_approval": (40, "Review Cancellation Terms", "presenting_approval"),
    "queued": (60, "Cancellation Authorized", "walking"),
    "executing": (60, "Submitting Cancellation", "cutting_subscription"),
    "verifying": (80, "Verifying Cancellation", "investigating"),
    "completed": (100, "Cancellation Verified", "returning_to_vault"),
    "paused": (0, "Review Required", "encountering_obstacle"),
    "rejected": (40, "Cancellation Declined", "sleeping"),
}


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def path():
    return Path(os.environ.get("RECOUP_DB_PATH", ".recoup/recoup.sqlite3")).expanduser().resolve()


@contextmanager
def database(write=False):
    conn = sqlite3.connect(path(), timeout=5, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize():
    path().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path())
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS mission (
                id TEXT PRIMARY KEY, status TEXT NOT NULL, revision INTEGER NOT NULL,
                terms TEXT, approval_id INTEGER, attempt_count INTEGER NOT NULL DEFAULT 0,
                error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS approvals (
                id INTEGER PRIMARY KEY, mission_id TEXT NOT NULL REFERENCES mission(id),
                user_id TEXT NOT NULL, account TEXT NOT NULL, action TEXT NOT NULL,
                terms TEXT NOT NULL, revision INTEGER NOT NULL, expires_at TEXT NOT NULL,
                UNIQUE(mission_id,revision)
            );
            CREATE TABLE IF NOT EXISTS events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL,
                mission_id TEXT, user_id TEXT NOT NULL, timestamp TEXT NOT NULL,
                revision INTEGER NOT NULL, payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS evidence (
                id INTEGER PRIMARY KEY, mission_id TEXT NOT NULL REFERENCES mission(id),
                source TEXT NOT NULL, timestamp TEXT NOT NULL, observed_state TEXT NOT NULL,
                confirmation_reference TEXT
            );
            CREATE TABLE IF NOT EXISTS financial_results (
                mission_id TEXT PRIMARY KEY REFERENCES mission(id), kind TEXT NOT NULL,
                amount_cents INTEGER NOT NULL, evidence_id INTEGER NOT NULL REFERENCES evidence(id)
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY, role TEXT NOT NULL, content TEXT NOT NULL, timestamp TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS traces (
                id INTEGER PRIMARY KEY, mission_id TEXT NOT NULL REFERENCES mission(id),
                attempt INTEGER NOT NULL, action TEXT NOT NULL, provider TEXT NOT NULL,
                workflow_version TEXT NOT NULL, started_at TEXT NOT NULL,
                expected_state TEXT NOT NULL, observed_state TEXT, latency_ms INTEGER,
                outcome TEXT NOT NULL
            );
            PRAGMA user_version=1;
            COMMIT;
        """)
    finally:
        conn.close()
    with database(write=True) as db:
        from backend import auto_mode, board_log, free_trials
        free_trials.initialize(db)
        auto_mode.initialize(db)
        board_log.initialize(db)
        rewards.initialize(db, USER)
        local_mail.initialize(db, USER)
        from backend import concert, workflow_followup
        concert.initialize(db)
        workflow_followup.initialize(db)
        import_demo_transactions(db, USER)
        waiting = os.getenv("RECOUP_DEMO_WAIT") == "1" or demo_auto_approve(db)
        stamp = now()
        created = db.execute(
            "INSERT OR IGNORE INTO mission(id,status,revision,created_at,updated_at) VALUES(?,?,?,?,?)",
            (MISSION, "waiting" if waiting else "discovered", 1, stamp, stamp),
        ).rowcount
        if created:
            set_demo_auto_approve(db, demo_auto_approve(db))
        if created and not waiting:
            record_gym_discovery(db)


def demo_auto_approve(db):
    setting = db.execute("""SELECT json_extract(payload,'$.enabled') FROM events
                            WHERE user_id=? AND type='demo.auto_approval'
                            ORDER BY event_id DESC LIMIT 1""", (USER,)).fetchone()
    if setting is not None:
        return bool(setting[0])
    return os.getenv("RECOUP_DEMO_AUTO_APPROVE", "1") == "1"


def set_demo_auto_approve(db, enabled):
    """Record the policy so the dashboard, worker and gateway share the same setting."""
    prior = db.execute("""SELECT json_extract(payload,'$.enabled') FROM events WHERE
        user_id=? AND type='demo.auto_approval' ORDER BY event_id DESC LIMIT 1""", (USER,)).fetchone()
    if prior is None or bool(prior[0]) != enabled:
        event(db, "demo.auto_approval", {"enabled": enabled})


def record_gym_discovery(db):
    charges = gym_recurrence(db, USER)
    if not charges:
        raise ValueError("Demo ledger does not contain the expected recurring membership.")
    for charge in charges:
        evidence(db, "Synthetic Checking Ledger",
                 f"Demo Fitness charge of ${charge['amount_cents']/100:.2f} on {charge['posted_on']}.",
                 charge["source_id"])
    event(db, "opportunity.discovered", {"source_ids": [charge["source_id"] for charge in charges]})
    message(db, "assistant", "I found a $50 monthly Demo Fitness membership in your demo account. I’ll check the cancellation terms.")


def begin_demo_discovery(db):
    if current(db)["status"] == "waiting":
        transition(db, "discovered", "mission.started")
        record_gym_discovery(db)


def current(db):
    return db.execute("SELECT * FROM mission WHERE id=?", (MISSION,)).fetchone()


def event(db, name, payload=None):
    db.execute(
        "INSERT INTO events(type,mission_id,user_id,timestamp,revision,payload) VALUES(?,?,?,?,?,?)",
        (name, MISSION, USER, now(), current(db)["revision"], json.dumps(payload or {})),
    )


def transition(db, status, event_type, error=None):
    db.execute(
        "UPDATE mission SET status=?,revision=revision+1,error=?,updated_at=? WHERE id=?",
        (status, error, now(), MISSION),
    )
    event(db, event_type, {"status": status})


def message(db, role, content):
    return db.execute("INSERT INTO messages(role,content,timestamp) VALUES(?,?,?)", (role, content, now())).lastrowid


def local_chat_cutoff(db):
    if os.getenv("RECOUP_PHOTON_ENABLED") == "1":
        return 0
    row = db.execute("""SELECT json_extract(payload, '$.through_id') FROM events
                        WHERE user_id=? AND type='message.history_cleared'
                        ORDER BY event_id DESC LIMIT 1""", (USER,)).fetchone()
    return row[0] if row else 0


def clear_local_chat(db):
    # Preserve message IDs referenced by workflow events and Photon delivery records.
    through_id = db.execute("SELECT COALESCE(MAX(id), 0) FROM messages").fetchone()[0]
    if through_id > local_chat_cutoff(db):
        event(db, "message.history_cleared", {"through_id": through_id})


def evidence(db, source, observed, reference=None):
    return db.execute(
        "INSERT INTO evidence(mission_id,source,timestamp,observed_state,confirmation_reference) VALUES(?,?,?,?,?)",
        (MISSION, source, now(), observed, reference),
    ).lastrowid


def mission(db):
    row = current(db)
    progress, action, animation = STATES[row["status"]]
    approval = row["approval_id"]
    terms = json.loads(row["terms"]) if row["terms"] else None
    return dict(
        id=MISSION, user_id=USER, account_id=ACCOUNT, title="Cancel Gym Membership", category="save",
        mission_type="cancel_subscription", merchant="Demo Fitness", status=row["status"],
        progress=progress, currency="USD", estimated_annual_savings_cents=(terms or {}).get("monthly_price_cents", 5000)*12,
        potential_recovery_cents=0, verified_recovery_cents=0, current_action=action,
        provider="playwright", integration_mode="offline", merchant_environment="sandbox",
        animation=animation, authorization_status=("rejected" if row["status"] == "rejected" else "approved" if approval else "pending"),
        authorization_id=str(approval) if approval else None,
        evidence_ids=[r[0] for r in db.execute("SELECT id FROM evidence WHERE mission_id=? ORDER BY id", (MISSION,))],
        attempt_count=row["attempt_count"], next_action_at=None, error=row["error"], revision=row["revision"],
        terms=terms, created_at=row["created_at"], updated_at=row["updated_at"],
    )


def dashboard(db):
    total = db.execute("SELECT COALESCE(SUM(amount_cents),0) FROM financial_results WHERE kind='annual_savings'").fetchone()[0]
    from backend import card_quotes
    item = mission(db)
    event_row = card_quotes.latest_event(db, USER)
    missions = [] if item["status"] == "waiting" else [item]
    potential = 0
    if event_row:
        missions.append(card_quotes.mission(event_row, USER))
        potential = json.loads(event_row["payload"])["potential_rewards_cents"]
    cash = db.execute("SELECT COALESCE(SUM(amount_cents),0) FROM ticket_refunds").fetchone()[0]
    return dict(verified_recovery_cents=cash, estimated_annual_savings_cents=total,
                pending_opportunities=int(item["status"] not in {"waiting", "completed", "rejected"}), missions=missions,
                potential_rewards_cents=potential, **rewards.totals(db, USER))
