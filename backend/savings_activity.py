"""Durable, public-safe progress for user-requested savings scans."""
from backend import board_log, store


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS savings_runs (
        id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, channel TEXT NOT NULL,
        started_at TEXT NOT NULL, finished_at TEXT, savings_cents INTEGER)""")
    db.execute("""CREATE TABLE IF NOT EXISTS savings_steps (
        run_id INTEGER NOT NULL REFERENCES savings_runs(id), sponsor TEXT NOT NULL,
        status TEXT NOT NULL, detail TEXT NOT NULL, updated_at TEXT NOT NULL,
        PRIMARY KEY(run_id, sponsor))""")


def step(db, run_id, sponsor, status, detail, *, transaction_ids=None):
    if run_id is None:
        return
    db.execute("""INSERT INTO savings_steps VALUES(?,?,?,?,?)
                  ON CONFLICT(run_id,sponsor) DO UPDATE SET status=excluded.status,
                  detail=excluded.detail,updated_at=excluded.updated_at""",
               (run_id, sponsor, status, detail, store.now()))
    payload = {"run_id": run_id, "sponsor": sponsor, "status": status}
    if transaction_ids is not None:
        payload["transaction_ids"] = transaction_ids
    store.event(db, "savings.progress", payload)


def start(db, channel, model_used):
    run_id = db.execute("INSERT INTO savings_runs(user_id,channel,started_at) VALUES(?,?,?)",
                        (store.USER, channel, store.now())).lastrowid
    photon = channel == "photon"
    step(db, run_id, "Photon", "used" if photon else "skipped",
         "Authenticated the incoming message from the linked conversation." if photon
         else "This request came from the dashboard chat.")
    step(db, run_id, "OpenAI", "used" if model_used else "local",
         "The Responses API recognized a savings request and selected the scan workflow." if model_used
         else "Recoup recognized the savings request using local rules.")
    return run_id


def analysis(db, run_id, subscriptions, executor, *, entries_checked):
    used = executor == "Recurring Payments Checked In smol"
    method = "An isolated smol machine checked the ledger." if used else executor + "."
    bills = ", ".join(f"{item['merchant']} (${item['monthly_cents']/100:.2f}/month)" for item in subscriptions)
    detail = (f"Checked {entries_checked} ledger entries for three equal charges, 27–32 days apart. "
              f"Found {len(subscriptions)} recurring payments" + (f": {bills}." if bills else "."))
    step(db, run_id, "smol Machines", "used" if used else "local", f"{method} {detail}")


def finish(db, run_id, deals, notte, trace_id):
    if run_id is None:
        return
    used = notte == "Read public offer with Notte"
    detail = "Read the public merchant offer." if used else notte + "."
    if deals:
        deal = deals[0]
        detail += (f" {deal['merchant']} bills ${deal['current_monthly_cents']/100:.2f}/month. "
                   f"The comparable offer costs ${deal['offer_monthly_cents']/100:.2f}/month, including taxes and fees. "
                   "Both plans match on service, speed, unlimited data and month-to-month terms. "
                   f"The first-year estimate includes ${deal['one_time_cost_cents']/100:.2f} in switching costs.")
    else:
        detail += " No comparable lower-priced plan qualified."
    step(db, run_id, "Notte", "used" if used else "local", detail)
    step(db, run_id, "TraceRoot", "used" if trace_id else "local",
         f"Scan trace ID: {trace_id}" if trace_id else "Recorded progress in the local event log.")
    db.execute("UPDATE savings_runs SET finished_at=?,savings_cents=? WHERE id=?",
               (store.now(), sum(d["estimated_annual_savings_cents"] for d in deals), run_id))


def notify_scan_complete(db, run_id):
    run = db.execute("SELECT savings_cents FROM savings_runs WHERE id=? AND finished_at IS NOT NULL",
                     (run_id,)).fetchone()
    if not run:
        return
    cents = run["savings_cents"] or 0
    result = (f"I found a comparable plan that could save you ${cents/100:,.2f} a year. "
              "Your plan hasn’t changed. Tap Opportunity Hub on the Saving Board to see the comparison."
              if cents else "I didn’t find a lower-priced comparable plan.")
    board_log.whatsapp_update(db, "savings", run_id, "complete", "Your savings scan is complete. " + result)


def latest(db, run_id=None):
    run = db.execute("SELECT * FROM savings_runs WHERE user_id=? AND (? IS NULL OR id=?) ORDER BY id DESC LIMIT 1",
                     (store.USER, run_id, run_id)).fetchone()
    if not run:
        return None
    rows = db.execute("SELECT sponsor,status,detail,updated_at FROM savings_steps WHERE run_id=?", (run["id"],))
    steps = [dict(row) for row in rows]
    for item in steps:
        if item["sponsor"] == "TraceRoot" and item["status"] in ("running", "used"):
            item["detail"] = ("Recording the savings scan." if item["status"] == "running"
                              else "Recorded the savings scan.")
    timeline = db.execute("""SELECT json_extract(payload,'$.sponsor') AS sponsor,
        json_extract(payload,'$.status') AS status, timestamp AS updated_at FROM events
        WHERE user_id=? AND type='savings.progress' AND json_extract(payload,'$.run_id')=?
        ORDER BY event_id""", (store.USER, run["id"]))
    return dict(run, steps=steps, timeline=[dict(event) for event in timeline])


def pending_invitation(db):
    latest = db.execute("""SELECT p.state,e.event_id FROM photon_replies p
        JOIN events e ON e.user_id=? AND e.type='message.created'
          AND json_extract(e.payload,'$.message_id')=p.reply_id
        WHERE p.message_id LIKE 'demo-start:%' ORDER BY p.reply_id DESC LIMIT 1""", (store.USER,)).fetchone()
    if not latest:
        unavailable = db.execute("""SELECT 1 FROM events WHERE user_id=? AND type='demo.invitation_unavailable'
            AND NOT EXISTS (SELECT 1 FROM events WHERE user_id=? AND type IN ('savings.requested','move.requested'))
            LIMIT 1""", (store.USER, store.USER)).fetchone()
        return "unavailable" if unavailable else None
    response = db.execute("""SELECT 1 FROM events WHERE user_id=? AND event_id>? AND
        (type IN ('savings.requested','move.requested') OR (type='savings.progress' AND json_extract(payload,'$.sponsor')='Photon'))
        LIMIT 1""", (store.USER, latest["event_id"])).fetchone()
    return None if response else latest["state"]
