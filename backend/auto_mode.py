"""Opt-in local scans and narrowly scoped, revocable gym cancellation authority."""
import json
import os
import time
from datetime import UTC, datetime, timedelta

from backend import board_log, browser_activity, deal_scan, discovery, engine, gym_browser, moving, savings_activity, store
from backend.integrations import photon_gateway, scan_tracing, smol_scan

SCAN_INTERVAL = timedelta(minutes=5)
PERMISSION_LIFETIME = timedelta(hours=24)
MIN_UNUSED_DAYS = 60
MERCHANT = "Demo Fitness"


def initialize(db):
    deal_scan.initialize(db)
    moving.initialize(db)
    browser_activity.initialize(db)
    savings_activity.initialize(db)
    photon_gateway.initialize(db)
    db.execute("""CREATE TABLE IF NOT EXISTS requested_scans (
        user_id TEXT PRIMARY KEY, requested_at TEXT NOT NULL, leased_until INTEGER NOT NULL DEFAULT 0
    )""")
    if "run_id" not in {row[1] for row in db.execute("PRAGMA table_info(requested_scans)")}:
        db.execute("ALTER TABLE requested_scans ADD COLUMN run_id INTEGER REFERENCES savings_runs(id)")
    db.execute("""CREATE TABLE IF NOT EXISTS auto_permissions (
        id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, mission_id TEXT NOT NULL,
        account TEXT NOT NULL, merchant TEXT NOT NULL, action TEXT NOT NULL,
        mission_revision INTEGER NOT NULL, terms TEXT NOT NULL, min_unused_days INTEGER NOT NULL,
        granted_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked_at TEXT
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS auto_settings (
        user_id TEXT PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0, revision INTEGER NOT NULL DEFAULT 1,
        permission_id INTEGER REFERENCES auto_permissions(id), last_scan_at TEXT, next_scan_at TEXT
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS auto_approvals (
        approval_id INTEGER PRIMARY KEY REFERENCES approvals(id), permission_id INTEGER NOT NULL REFERENCES auto_permissions(id),
        usage_evidence TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS auto_notified_deals (
        user_id TEXT NOT NULL, deal_id TEXT NOT NULL, summary TEXT NOT NULL,
        PRIMARY KEY(user_id, deal_id)
    )""")
    db.execute("INSERT OR IGNORE INTO auto_settings(user_id) VALUES(?)", (store.USER,))


def _settings(db):
    return db.execute("SELECT * FROM auto_settings WHERE user_id=?", (store.USER,)).fetchone()


def _permission(db, settings):
    return db.execute("SELECT * FROM auto_permissions WHERE id=? AND user_id=?",
                      (settings["permission_id"], store.USER)).fetchone()


def _active(permission):
    return permission and permission["revoked_at"] is None and datetime.fromisoformat(permission["expires_at"]) > datetime.now(UTC)


def _armed(db, settings, permission):
    if not settings["enabled"] or not _active(permission):
        return False
    mission = store.current(db)
    if mission["terms"] != permission["terms"]:
        return False
    if mission["status"] == "awaiting_approval":
        return mission["revision"] == permission["mission_revision"]
    if mission["status"] == "queued":
        return db.execute("SELECT 1 FROM auto_approvals WHERE approval_id=? AND permission_id=?",
                          (mission["approval_id"], permission["id"])).fetchone() is not None
    return False


def state(db):
    settings = _settings(db)
    permission = _permission(db, settings)
    enabled = bool(settings["enabled"])
    active = _armed(db, settings, permission)
    scope = None
    if active:
        terms = json.loads(permission["terms"])
        scope = {key: permission[key] for key in (
            "user_id", "mission_id", "account", "merchant", "action", "mission_revision", "min_unused_days", "expires_at"
        )}
        scope.update(max_fee_cents=terms["fee_cents"], monthly_price_cents=terms["monthly_price_cents"],
                     effective_date=terms["effective_date"])
    status = "off"
    if enabled:
        status = "scanning_and_cancellation" if active else "scanning_only"
    return dict(enabled=enabled, allow_gym_cancel=active, revision=settings["revision"],
                expires_at=permission["expires_at"] if active else None,
                last_scan_at=settings["last_scan_at"], next_scan_at=settings["next_scan_at"], status=status,
                scope=scope, **deal_scan.latest(db, store.USER))


def configure(db, values):
    settings = _settings(db)
    if type(values.get("revision")) is not int or values["revision"] != settings["revision"]:
        raise engine.Conflict("Auto Mode changed. Review its current settings.")
    enabled, allow = values.get("enabled"), values.get("allow_gym_cancel")
    if type(enabled) is not bool or type(allow) is not bool or (allow and not enabled):
        raise ValueError("Enable scanning to grant a gym cancellation permission.")
    current = _permission(db, settings)
    if enabled == bool(settings["enabled"]) and allow == _armed(db, settings, current) and (allow or not current):
        return state(db)
    mission = store.current(db)
    linked = db.execute("SELECT permission_id FROM auto_approvals WHERE approval_id=?",
                        (mission["approval_id"],)).fetchone()
    stamp = store.now()
    if current:
        # The executing transition commits the write intent before opening the
        # merchant confirmation page. A revocation cannot recall that operation.
        if linked and linked[0] == current["id"] and mission["status"] == "executing":
            store.message(db, "assistant", "Your standing permission has ended. The previously authorized cancellation was already dispatched for submission. I’ll check its outcome.")
        db.execute("UPDATE auto_permissions SET revoked_at=? WHERE id=?", (stamp, current["id"]))
        if linked and linked[0] == current["id"] and mission["status"] == "queued":
            db.execute("UPDATE mission SET approval_id=NULL WHERE id=?", (store.MISSION,))
            store.transition(db, "awaiting_approval", "mission.awaiting_approval")
            store.message(db, "assistant", "The standing permission was withdrawn before submission. Review the membership to approve it manually.")
    permission_id = None
    if allow:
        revision = values.get("mission_revision")
        if (mission["status"] != "awaiting_approval" or type(revision) is not int or revision != mission["revision"]
                or not mission["terms"] or json.loads(mission["terms"]).get("fee_cents") != 0):
            raise engine.Conflict("Review the current fee-free gym cancellation terms before granting permission.")
        expires = (datetime.now(UTC) + PERMISSION_LIFETIME).isoformat()
        permission_id = db.execute(
            """INSERT INTO auto_permissions(user_id,mission_id,account,merchant,action,mission_revision,
                    terms,min_unused_days,granted_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (store.USER, store.MISSION, store.ACCOUNT, MERCHANT, "cancel_subscription", revision,
             mission["terms"], MIN_UNUSED_DAYS, stamp, expires),
        ).lastrowid
    db.execute("""UPDATE auto_settings SET enabled=?,permission_id=?,revision=revision+1,next_scan_at=?
                  WHERE user_id=?""", (enabled, permission_id, stamp if enabled else None, store.USER))
    store.event(db, "auto_mode.configured", {"enabled": enabled, "allow_gym_cancel": allow})
    return state(db)


def _eligible(permission, usage, terms, revision):
    return bool(_active(permission)
                and permission["user_id"] == store.USER and permission["mission_id"] == store.MISSION
                and permission["merchant"] == MERCHANT and permission["account"] == store.ACCOUNT
                and permission["action"] == "cancel_subscription" and permission["mission_revision"] == revision
                and terms and json.loads(terms) == json.loads(permission["terms"]) and json.loads(terms)["fee_cents"] == 0
                and usage and usage.get("eligible") is True and usage.get("merchant") == MERCHANT
                and usage.get("account_id") == store.ACCOUNT and usage.get("as_of") == deal_scan.DEMO_DATE.isoformat()
                and type(usage.get("unused_days")) is int and usage["unused_days"] >= MIN_UNUSED_DAYS
                and usage.get("threshold_days") == MIN_UNUSED_DAYS and usage.get("evidence"))


def can_submit(db, approval):
    """For standing approvals, reread the usage fixture and current authorization at dispatch."""
    link = db.execute("SELECT permission_id FROM auto_approvals WHERE approval_id=?", (approval["id"],)).fetchone()
    if not link:
        return True  # Explicit, one-time manual approval is checked by engine.submit.
    settings = _settings(db)
    if not settings["enabled"] or settings["permission_id"] != link[0]:
        return False
    with deal_scan.FIXTURE.open(encoding="utf-8") as source:
        fixture = json.load(source)
    usage = deal_scan.gym_usage(fixture.get("attendance") if fixture.get("user_id") == store.USER else None)
    return _eligible(_permission(db, settings), usage, approval["terms"], approval["revision"])


def _notify_deals(db, deals):
    for deal in deals:
        summary = (f"I found a plan from {deal['merchant']} for "
                   f"${deal['offer_monthly_cents']/100:.2f} a month, down from ${deal['current_monthly_cents']/100:.2f}. "
                   f"That could save ${deal['estimated_annual_savings_cents']/100:.2f} per year.")
        notify(db, deal["id"], summary)


def notify(db, finding_id, summary):
    changed = db.execute(
        """INSERT INTO auto_notified_deals VALUES(?,?,?)
           ON CONFLICT(user_id,deal_id) DO UPDATE SET summary=excluded.summary
           WHERE auto_notified_deals.summary != excluded.summary""",
        (store.USER, finding_id, summary),
    ).rowcount
    if changed:
        message_id = store.message(db, "assistant", summary)
        store.event(db, "message.created", {"message_id": message_id, "finding_id": finding_id})
        binding = os.getenv("RECOUP_PHOTON_BINDING")
        if os.getenv("RECOUP_PHOTON_ENABLED") == "1" and binding:
            key = f"auto-scan:{message_id}"
            db.execute("""INSERT INTO photon_replies(binding,event_id,message_id,reply_id)
                          VALUES(?,?,?,?)""", (binding, key, key, message_id))


def overview(db):
    row = db.execute("""SELECT payload FROM events WHERE user_id=? AND type IN ('auto_mode.scanned','savings.scanned')
                        ORDER BY event_id DESC LIMIT 1""", (store.USER,)).fetchone()
    last = json.loads(row[0]) if row else {}
    settings = _settings(db)
    binding = os.getenv("RECOUP_PHOTON_BINDING")
    photon = "Dashboard chat"
    if os.getenv("RECOUP_PHOTON_ENABLED") == "1" and binding:
        delivery = db.execute("""SELECT state FROM photon_replies WHERE binding=? AND message_id LIKE 'auto-scan:%'
                                 ORDER BY reply_id DESC LIMIT 1""", (binding,)).fetchone()
        photon = f"Last notification {delivery[0]}" if delivery else "Linked · awaiting notification"
    return dict(enabled=bool(settings["enabled"]), last_scan_at=settings["last_scan_at"],
                smol=last.get("smol", "Awaiting Scan" if not row else "Local Analysis"),
                notte=last.get("notte", "Awaiting offer check"), photon=photon,
                traceroot=last.get("trace_id") or ("Local scan event" if row else "Awaiting first scan"),
                subscriptions=last.get("subscriptions", []), latest_notice=last.get("notice"))


def tick(run_scan=None):
    with store.database() as db:
        manual = db.execute("SELECT leased_until FROM requested_scans WHERE user_id=?", (store.USER,)).fetchone()
        settings = _settings(db)
        scheduled = settings["enabled"] and settings["next_scan_at"] <= store.now()
    if manual and manual[0] <= time.time():
        lease = int(time.time()) + 90
        with store.database(write=True) as db:
            claimed = db.execute("""UPDATE requested_scans SET leased_until=? WHERE user_id=? AND leased_until<=?""",
                                 (lease, store.USER, int(time.time()))).rowcount
        if claimed:
            try:
                return (run_scan or finish_scan)(None, lease)
            except Exception:
                with store.database(write=True) as db:
                    interrupted = db.execute("""SELECT s.run_id,s.sponsor FROM savings_steps s
                        JOIN requested_scans q ON q.run_id=s.run_id
                        WHERE q.user_id=? AND q.leased_until=? AND s.status='running'""",
                        (store.USER, lease)).fetchall()
                    for step in interrupted:
                        savings_activity.step(db, step["run_id"], step["sponsor"], "retry",
                                             "The worker was interrupted and will retry after its lease expires.")
                raise
    if not scheduled:
        return False
    with store.database(write=True) as db:
        settings = _settings(db)
        stamp = datetime.now(UTC)
        if not settings["enabled"] or datetime.fromisoformat(settings["next_scan_at"]) > stamp:
            return False
        next_due = (stamp + SCAN_INTERVAL).isoformat()
        db.execute("UPDATE auto_settings SET next_scan_at=? WHERE user_id=?", (next_due, store.USER))
        revision = settings["revision"]
    return (run_scan or finish_scan)(revision, next_due)


def finish_scan(revision, next_due):
    with store.database(write=True) as db:
        job = db.execute("SELECT run_id FROM requested_scans WHERE user_id=? AND leased_until=?",
                         (store.USER, next_due)).fetchone() if revision is None else None
        run_id = job["run_id"] if job else None
        rows = discovery.charge_rows(db, store.USER, deal_scan.DEMO_DATE)
        savings_activity.step(db, run_id, "smol Machines", "running",
                             f"Checking {len(rows)} ledger entries for recurring payments.")
        trace_id = scan_tracing.current_id()
        if trace_id:
            savings_activity.step(db, run_id, "TraceRoot", "running", f"Recording scan trace {trace_id}.")
    with scan_tracing.measure("savings.scan_ledger") as analysis:
        subscriptions, executor = smol_scan.analyze(rows, deal_scan.DEMO_DATE)
    if run_id is not None:
        with store.database(write=True) as db:
            active = db.execute("SELECT 1 FROM requested_scans WHERE run_id=? AND leased_until=?",
                                (run_id, next_due)).fetchone()
            if not active:
                return False
            board_log.scanned(db, "savings", run_id, rows, subscriptions, executor, analysis.ms, analysis.traced)
            savings_activity.analysis(db, run_id, subscriptions, executor, entries_checked=len(rows))
            board_log.whatsapp_update(db, "savings", run_id, "ledger-reviewed",
                f"I checked {len(rows)} transactions and found {len(subscriptions)} recurring payments. "
                "I’m checking the merchant’s internet offer now.")
            internet_charges = [
                discovery.billed_transaction(db, store.USER, sub["account_id"], sub["merchant"],
                                             sub["monthly_cents"], as_of=deal_scan.DEMO_DATE.isoformat())
                for sub in subscriptions if sub["merchant"] == deal_scan.INTERNET
            ]
            savings_activity.step(db, run_id, "Notte", "running",
                                  "Checking the merchant catalog for an equivalent plan.",
                                  transaction_ids=[source for source in internet_charges if source])
    with scan_tracing.measure("savings.read_offer") as lookup:
        offer, notte = gym_browser.read_catalog_offer()
    with store.database(write=True) as db:
        settings = _settings(db)
        manual = revision is None
        if manual:
            claimed = db.execute("DELETE FROM requested_scans WHERE user_id=? AND leased_until=?",
                                 (store.USER, next_due)).rowcount
            if not claimed:
                return False
        elif not settings["enabled"] or settings["revision"] != revision or settings["next_scan_at"] != next_due:
            return False
        result = deal_scan.scan(db, store.USER, offer, subscriptions)
        deals = result["deals"]
        db.execute("UPDATE auto_settings SET last_scan_at=? WHERE user_id=?", (store.now(), store.USER))
        if manual:
            board_log.operation(db, "savings", run_id, "Notte", "Read Internet Offer",
                                "Read the public merchant offer." if notte == "Read public offer with Notte" else notte,
                                "Notte" if notte == "Read public offer with Notte" else "Local Catalog",
                                lookup.ms, traced=lookup.traced)
            savings_activity.finish(db, run_id, deals, notte, trace_id)
            savings_activity.notify_scan_complete(db, run_id)
            summary = ("No comparable lower-priced plan was found." if not deals else
                       f"{deals[0]['merchant']}: potential annual savings of "
                       f"${deals[0]['estimated_annual_savings_cents']/100:.2f}.")
            store.event(db, "savings.scanned", dict(deals_found=len(deals), subscriptions=subscriptions,
                        smol=executor, notte=notte, trace_id=scan_tracing.current_id(), notice=summary))
            return True
        others = [sub for sub in subscriptions if all(sub["merchant"] != d["merchant"] for d in deals)]
        if others:
            items = ", ".join(f"{s['merchant']} (${s['monthly_cents']/100:.2f}/month)" for s in others)
            notify(db, "recurring-payments", "I found recurring payments to review: " + items + ".")
        _notify_deals(db, deals)
        permission = _permission(db, settings)
        mission = store.current(db)
        usage = result["usage"]
        if mission["status"] == "awaiting_approval" and _eligible(permission, usage, mission["terms"], mission["revision"]):
            store.evidence(db, "Demo Fitness Attendance Records", usage["evidence"], usage["as_of"])
            approved = engine.decide(db, mission["revision"], True, standing=True)
            db.execute("INSERT INTO auto_approvals VALUES(?,?,?)",
                       (approved["authorization_id"], permission["id"], json.dumps(usage)))
        notice = db.execute("""SELECT m.content FROM messages m JOIN events e
                             ON json_extract(e.payload,'$.message_id')=m.id
                             WHERE e.user_id=? AND json_extract(e.payload,'$.finding_id') IS NOT NULL
                             ORDER BY m.id DESC LIMIT 1""", (store.USER,)).fetchone()
        store.event(db, "auto_mode.scanned", dict(deals_found=len(deals), subscriptions=subscriptions,
                    smol=executor, notte=notte, trace_id=scan_tracing.current_id(), notice=notice[0] if notice else None))
        return True
