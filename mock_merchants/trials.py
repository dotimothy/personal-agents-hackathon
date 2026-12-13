"""Synthetic trial accounts and fee-free renewal cancellation forms."""
import json
from html import escape
from pathlib import Path
from urllib.parse import parse_qs

from mock_merchants import portal
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS trial_accounts (
        source_id TEXT PRIMARY KEY, merchant TEXT, ends_on TEXT, monthly_cents INTEGER,
        fee_cents INTEGER DEFAULT 0, status TEXT DEFAULT 'active', receipt TEXT)""")
    fixture = Path(__file__).resolve().parents[1] / "data/demo_trials.json"
    for trial in json.loads(fixture.read_text()):
        db.execute("""INSERT OR IGNORE INTO trial_accounts(source_id,merchant,ends_on,monthly_cents)
            VALUES(:source_id,:merchant,:ends_on,:monthly_cents)""", trial)


def install(app, database, signature):
    def account(db, key):
        row = db.execute("SELECT * FROM trial_accounts WHERE source_id=?", (key,)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown trial account")
        return dict(row)

    def view(row, reviewing=False):
        key = escape(row["source_id"])
        merchant = row["merchant"]
        price = portal.money(row["monthly_cents"])
        ends = portal.day(row["ends_on"])
        cancelled = row["status"] == "cancelled"
        if cancelled:
            title, heading = "Trial Cancellation Confirmed", "Cancellation Receipt"
            intro = "Automatic renewal is off. You can return to your account to check this receipt."
            action = ""
        elif reviewing:
            title, heading = "Review Trial Cancellation", "Cancellation Terms"
            intro = "Check the renewal price and the cancellation fee before turning off your trial renewal."
            action = (f'<form method="post" action="/trials/{key}/cancel"><input type="hidden" name="terms" '
                      f'value="{signature(row)}"><button>Cancel Free Trial</button></form>'
                      f'<a href="/trials/{key}">Keep Trial</a>')
        else:
            title, heading = "Your Subscription", "Plan & Billing"
            intro = "Manage your free trial and the monthly subscription scheduled to follow it."
            action = f'<a class="cta" href="/trials/{key}/review">Manage Renewal</a>'
        record = (f'<output id="trial" data-account="{key}" data-merchant="{escape(merchant)}" data-ends="{escape(row["ends_on"])}" '
                  f'data-price="{row["monthly_cents"]}" data-fee="{row["fee_cents"]}" data-status="{escape(row["status"])}" '
                  f'data-receipt="{escape(row["receipt"] or "")}"></output>')
        rows = [portal.field("Trial End Date", ends), portal.field("Monthly Renewal", price),
                portal.field("Automatic Renewal", "Off" if cancelled else "On"),
                portal.field("Cancellation Fee", portal.money(row["fee_cents"]))]
        if row["receipt"]:
            rows.append(portal.field("Confirmation Reference", row["receipt"]))
        billing = ("The cancelled trial will not convert to a paid subscription." if cancelled else
                   f"Your trial is scheduled to renew at {price} per month on {ends}.")
        content = (record + "<dl>" + "".join(rows) + "</dl>" +
                   f'<details><summary>Renewal Terms</summary><p>{billing}</p></details><div class="actions">{action}</div>')
        return portal.render("canvas" if key=="trial_canvas" else "audio", title, intro,
                             merchant + " Membership", "Renewal Status" if cancelled else "After Your Trial",
                             "Renewal Off" if cancelled else price + "/mo", billing,
                             heading, "Cancelled" if cancelled else "Free Trial", content, confirmed=cancelled)

    @app.get("/trials/{key}", response_class=HTMLResponse)
    def trial_account(key: str):
        with database() as db:
            return view(account(db, key))

    @app.get("/trials/{key}/review", response_class=HTMLResponse)
    def review_trial(key: str):
        with database() as db:
            return view(account(db, key), reviewing=True)

    @app.post("/trials/{key}/cancel", response_class=HTMLResponse)
    async def cancel_trial(key: str, request: Request):
        if request.headers.get("origin") != str(request.base_url).rstrip("/"):
            raise HTTPException(403)
        fields = parse_qs((await request.body()).decode())
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            row = account(db, key)
            if fields.get("terms") != [signature(row)] or row["fee_cents"] != 0 or row["status"] != "active":
                raise HTTPException(409, "Trial terms changed")
            db.execute("UPDATE trial_accounts SET status='cancelled',receipt=? WHERE source_id=?",
                       ("DEMO-"+key.upper(),key))
            return view(account(db,key))
