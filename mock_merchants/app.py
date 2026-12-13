"""Stateful, loopback-only synthetic merchant for the offline demo."""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path
from urllib.parse import parse_qs

from mock_merchants import offers, portal, ticket, transactions, trials

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware


@contextmanager
def database():
    path = Path(os.getenv("RECOUP_MERCHANT_DB_PATH", ".recoup/merchant.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        with connection:
            yield connection


@asynccontextmanager
async def lifespan(app):
    app.state.signing_key = secrets.token_bytes(32)
    with database() as db:
        db.execute("PRAGMA journal_mode=WAL")
        trials.initialize(db)
        ticket.initialize(db)
        db.execute("""
            CREATE TABLE IF NOT EXISTS membership (
                id INTEGER PRIMARY KEY CHECK (id=1),
                status TEXT NOT NULL,
                monthly_price_cents INTEGER NOT NULL,
                fee_cents INTEGER NOT NULL,
                effective_date TEXT NOT NULL,
                confirmation_reference TEXT
            )""")
        db.execute("""
            INSERT OR IGNORE INTO membership VALUES
            (1, 'active', 5000, 0, '2027-01-01', NULL)""")
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


def membership(db):
    return dict(db.execute("SELECT * FROM membership WHERE id=1").fetchone())


def signature(record):
    payload = json.dumps(record, sort_keys=True).encode()
    return hmac.new(app.state.signing_key, payload, hashlib.sha256).hexdigest()


def page(title, record, action=""):
    labels = [
        ("status", "Membership Status", record["status"].title()),
        ("monthly_price_cents", "Monthly Price", f"${record['monthly_price_cents'] / 100:.2f}"),
        ("fee_cents", "Cancellation Fee", f"${record['fee_cents'] / 100:.2f}"),
        ("effective_date", "Cancellation Effective Date", record["effective_date"]),
        ("confirmation_reference", "Confirmation Reference", record["confirmation_reference"] or "Pending"),
    ]
    rows = "".join(portal.field(label, text, key, record[key] if record[key] is not None else "")
                   for key, label, text in labels)
    ended = record["status"] == "cancelled"
    reviewing = title == "Review Cancellation Terms"
    intro = ("Your cancellation was recorded. Keep the confirmation reference for your records." if ended else
             "Check the effective date and final fee before ending your membership." if reviewing else
             "Manage your monthly dues and review your membership terms.")
    details = '<details><summary>Membership Billing Details</summary><p>Monthly dues are billed until the membership ends on the effective date shown above.</p></details>'
    return portal.render("gym", title, intro, "Monthly Membership", "Membership Dues",
                         portal.money(record["monthly_price_cents"]) + "/mo", "Demo Fitness monthly billing",
                         "Membership Details", "Cancelled" if ended else "Active",
                         f'<dl>{rows}</dl>{details}<div class="actions">{action}</div>', confirmed=ended)


@app.get("/health")
def health():
    return {"status": "ok", "simulation": True}


@app.get("/transactions/{source_id}")
def transaction_receipt(source_id: str, agent: bool = False):
    with database() as db:
        return transactions.receipt(source_id, db, agent)


@app.get("/")
@app.get("/gym")
def account():
    with database() as db:
        record = membership(db)
    action = ""
    if record["status"] == "active":
        label = "Manage Membership" if os.getenv("RECOUP_GYM_NEW_LABELS") == "1" else "Review Cancellation"
        action = f'<a class="cta" href="/gym/review">{label}</a>'
    return page("Your Membership", record, action)


def final_terms(db):
    record = membership(db)
    if os.getenv("RECOUP_GYM_HIDDEN_FEE") == "1":
        record["fee_cents"] += 1500
    return record


@app.get("/gym/review")
def review():
    with database() as db:
        record = final_terms(db)
    label = "End Membership" if os.getenv("RECOUP_GYM_NEW_LABELS") == "1" else "Confirm Cancellation"
    form = f"""<form action="/gym/cancel" method="post">
        <input type="hidden" name="terms" value="{signature(record)}">
        <button type="submit">{label}</button></form>
        <a href="/gym">Keep Membership</a>"""
    return page("Review Cancellation Terms", record, form)


@app.post("/gym/cancel")
async def cancel(request: Request):
    if request.headers.get("origin") != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Use the local review form.")
    terms = parse_qs((await request.body()).decode("ascii", errors="replace")).get("terms", [])
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        record = final_terms(db)
        if terms != [signature(record)] or record["fee_cents"] != 0 or record["status"] != "active":
            raise HTTPException(409, "Review the current membership terms.")
        record.update(status="cancelled", confirmation_reference="DEMO-GYM-0001")
        if os.getenv("RECOUP_GYM_FALSE_SUCCESS") != "1":
            db.execute("UPDATE membership SET status=?, confirmation_reference=? WHERE id=1",
                       (record["status"], record["confirmation_reference"]))
    return page("Cancellation Confirmation", record, '<a href="/gym">View Membership</a>')


@app.get("/offers/internet", response_class=HTMLResponse)
def public_offer():
    fixture = Path(__file__).resolve().parents[1] / "data" / "auto_demo.json"
    offer = json.loads(fixture.read_text())["internet"]["offer"]
    return offers.sheet(offer)

from mock_merchants import move
move.install(app, database, signature)
trials.install(app, database, signature)
ticket.install(app, database, signature)
