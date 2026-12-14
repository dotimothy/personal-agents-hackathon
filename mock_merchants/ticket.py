"""A synthetic concert merchant with its own order and refundable-ticket policy."""
from urllib.parse import parse_qs

from fastapi import HTTPException, Request
from mock_merchants import portal

SOURCE = "demo_john_summit"


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS concert_order (
        id INTEGER PRIMARY KEY, price_cents INTEGER, fee_cents INTEGER, refundable INTEGER,
        status TEXT, receipt TEXT)""")
    db.execute("INSERT OR IGNORE INTO concert_order VALUES(1,12500,0,1,'valid',NULL)")

    db.execute("""CREATE TABLE IF NOT EXISTS concert_credits (
        receipt TEXT PRIMARY KEY, amount_cents INTEGER NOT NULL, posted_at TEXT NOT NULL)""")
    post_credit(db)


def post_credit(db):
    db.execute("""INSERT OR IGNORE INTO concert_credits
        SELECT receipt, price_cents, CURRENT_TIMESTAMP FROM concert_order
        WHERE id=1 AND status='cancelled' AND receipt IS NOT NULL AND fee_cents=0 AND refundable=1 AND price_cents>0""")


def view(db, *, stage="order", signature=None):
    row = dict(db.execute("SELECT * FROM concert_order WHERE id=1").fetchone())
    cancelled = row["status"] == "cancelled"
    price = portal.money(row["price_cents"])
    refund = row["price_cents"] - row["fee_cents"] if row["refundable"] else 0
    fields = [("Ticket Seller","Nightline Tickets · John Summit"), ("Date Posted","Dec 7, 2026"),
              ("Admission","General Admission · One Ticket"), ("Paid",price),
              ("Cancellation Fee",portal.money(row["fee_cents"])), ("Refund If Cancelled",portal.money(refund))]
    credit = db.execute("SELECT amount_cents FROM concert_credits WHERE receipt=?", (row["receipt"],)).fetchone()
    if cancelled:
        fields += [("Refund Status","Posted · Original Payment Method" if credit else "Pending · Original Payment Method"),("Confirmation",row["receipt"])]
    content = (f'<output id="ticket-order" data-source="{SOURCE}" data-price="{row["price_cents"]}" '
               f'data-fee="{row["fee_cents"]}" data-refund="{refund}" data-status="{row["status"]}" '
               f'data-credit-cents="{credit[0] if credit else ""}" data-receipt="{row["receipt"] or ""}"></output><dl>'
               + "".join(portal.field(k,v) for k,v in fields) + "</dl>")
    if stage == "agent" and not cancelled:
        content += '<div class="actions"><a class="cta" href="/ticket/review">Review Ticket Cancellation</a></div>'
    elif stage == "review" and not cancelled and refund == row["price_cents"]:
        content += (f'<form class="actions" method="post" action="/ticket/cancel"><input type="hidden" name="terms" '
                    f'value="{signature(row)}"><button>Cancel Ticket</button></form>')
    elif stage == "order":
        content += '<div class="actions"><a href="/?view=transactions">Back To Transactions</a></div>'
    return portal.render("tickets","John Summit","Nightline Live · Synthetic Concert Order","John Summit",
                         "Ticket Total",price,"General admission for one guest.",
                         "Cancellation Receipt" if cancelled else "Cancellation Terms" if stage=="review" else "Order Details",
                         "Cancelled" if cancelled else "Valid Ticket",content,confirmed=cancelled)


def install(app, database, signature):
    @app.get("/ticket/order")
    def ticket_order(agent: bool = False):
        with database() as db:
            return view(db, stage="agent" if agent else "order")

    @app.get("/ticket/review")
    def review_ticket():
        with database() as db:
            return view(db,stage="review",signature=signature)

    @app.post("/ticket/cancel")
    async def cancel_ticket(request: Request):
        if request.headers.get("origin") != str(request.base_url).rstrip("/"):
            raise HTTPException(403)
        fields = parse_qs((await request.body()).decode())
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            row = dict(db.execute("SELECT * FROM concert_order WHERE id=1").fetchone())
            if (fields.get("terms") != [signature(row)] or row["status"] != "valid" or
                    row["fee_cents"] != 0 or not row["refundable"]):
                raise HTTPException(409,"Ticket terms changed")
            db.execute("UPDATE concert_order SET status='cancelled', receipt='NL-JS-1042' WHERE id=1")
            post_credit(db)
            return view(db)
