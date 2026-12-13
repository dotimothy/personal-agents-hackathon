"""A transaction-scoped local mailbox for the fictional laptop adjustment.

Call initialize, send_request and process_pending inside the caller's SQLite
write transaction. Delivery consists solely of rows in this database.
"""
from datetime import UTC, datetime

CASE_ID = "laptop_price_adjustment"
MERCHANT = "Demo Electronics"
RECEIPT = "DEMO-LAPTOP-1499"
BUYER = "shopper@recoup.invalid"
DESTINATION = "adjustments@demo-electronics.invalid"
PURCHASE_CENTS = 149900
ELIGIBLE_CENTS = 129900
MAX_FEE_CENTS = 0


class Conflict(Exception):
    """The request no longer matches an available approval."""


def _now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _message(db, user_id, kind, sender, recipient, subject, body):
    direction = "outbound" if kind == "request" else "inbound"
    db.execute(
        """INSERT INTO local_mail_messages
           (user_id, case_id, kind, direction, sender, recipient, subject, body, created_at)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (user_id, CASE_ID, kind, direction, sender, recipient, subject, body, _now()),
    )


def initialize(db, user_id):
    # Execute separately so schema creation participates in the outer transaction.
    db.execute("""
        CREATE TABLE IF NOT EXISTS local_mail_cases (
            user_id TEXT NOT NULL, id TEXT NOT NULL, merchant TEXT NOT NULL,
            receipt_reference TEXT NOT NULL, destination TEXT NOT NULL,
            purchase_price_cents INTEGER NOT NULL, eligible_price_cents INTEGER NOT NULL,
            max_fee_cents INTEGER NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL,
            PRIMARY KEY(user_id, id)
        )""")
    db.execute("""
        CREATE TABLE IF NOT EXISTS local_mail_messages (
            id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, case_id TEXT NOT NULL,
            kind TEXT NOT NULL, direction TEXT NOT NULL, sender TEXT NOT NULL,
            recipient TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL,
            UNIQUE(user_id, case_id, kind),
            FOREIGN KEY(user_id, case_id) REFERENCES local_mail_cases(user_id, id)
        )""")
    db.execute("""
        CREATE TABLE IF NOT EXISTS local_mail_approvals (
            user_id TEXT NOT NULL, case_id TEXT NOT NULL, approved_revision INTEGER NOT NULL,
            action TEXT NOT NULL, merchant TEXT NOT NULL, receipt_reference TEXT NOT NULL,
            sender TEXT NOT NULL, recipient TEXT NOT NULL, purchase_price_cents INTEGER NOT NULL,
            eligible_price_cents INTEGER NOT NULL, max_fee_cents INTEGER NOT NULL,
            currency TEXT NOT NULL, consumed_at TEXT NOT NULL,
            PRIMARY KEY(user_id, case_id),
            FOREIGN KEY(user_id, case_id) REFERENCES local_mail_cases(user_id, id)
        )""")
    created = db.execute(
        """INSERT INTO local_mail_cases VALUES(?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(user_id,id) DO NOTHING""",
        (user_id, CASE_ID, MERCHANT, RECEIPT, DESTINATION, PURCHASE_CENTS, ELIGIBLE_CENTS,
         MAX_FEE_CENTS, "awaiting_approval", 1),
    ).rowcount
    if created:
        _message(db, user_id, "receipt", "receipts@demo-electronics.invalid", BUYER,
                 "Your Laptop Receipt", f"Receipt {RECEIPT}. One demo laptop purchased for $1,499.00 USD.")


def state(db, user_id):
    refund = db.execute(
        """SELECT id, status, revision, merchant, receipt_reference, destination,
                  purchase_price_cents, eligible_price_cents, max_fee_cents,
                  purchase_price_cents - eligible_price_cents AS potential_recovery_cents
           FROM local_mail_cases WHERE user_id=? AND id=?""", (user_id, CASE_ID),
    ).fetchone()
    if refund is None:
        raise ValueError("No local demo receipt for this user.")
    rows = db.execute(
        """SELECT id,direction,sender,recipient,subject,body,created_at FROM local_mail_messages
           WHERE user_id=? AND case_id=? ORDER BY id""", (user_id, CASE_ID),
    )
    return {"provider": "local_mail", "simulation": True,
            "messages": [dict(row) for row in rows],
            "refund": dict(refund, currency="USD", verified_recovery_cents=0)}


def send_request(db, user_id, revision):
    """Consume one explicit approval for the fixed receipt, amount, destination and zero fee."""
    if type(revision) is not int or revision < 1:
        raise Conflict("Review the current price adjustment before approving.")
    changed = db.execute(
        """UPDATE local_mail_cases SET status='awaiting_merchant', revision=revision+1
           WHERE user_id=? AND id=? AND revision=? AND status='awaiting_approval'
             AND merchant=? AND receipt_reference=? AND destination=?
             AND purchase_price_cents=? AND eligible_price_cents=? AND max_fee_cents=?""",
        (user_id, CASE_ID, revision, MERCHANT, RECEIPT, DESTINATION, PURCHASE_CENTS,
         ELIGIBLE_CENTS, MAX_FEE_CENTS),
    ).rowcount
    if not changed:
        raise Conflict("The price adjustment has changed or was already requested.")
    db.execute(
        """INSERT INTO local_mail_approvals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (user_id, CASE_ID, revision, "send_price_adjustment_request", MERCHANT, RECEIPT,
         BUYER, DESTINATION, PURCHASE_CENTS, ELIGIBLE_CENTS, MAX_FEE_CENTS, "USD", _now()),
    )
    _message(db, user_id, "request", BUYER, DESTINATION, "Laptop Price Adjustment Request",
             f"Please review receipt {RECEIPT} for a $200.00 price adjustment. The laptop cost $1,499.00 "
             "and now qualifies at $1,299.00. I authorize no fee.")
    return state(db, user_id)


def process_pending(db, user_id):
    """Record one controlled merchant response. A reply carries no settlement evidence."""
    changed = db.execute(
        """UPDATE local_mail_cases SET status='merchant_promised', revision=revision+1
           WHERE user_id=? AND id=? AND status='awaiting_merchant' AND EXISTS (
               SELECT 1 FROM local_mail_approvals AS a JOIN local_mail_messages AS m
               ON m.user_id=a.user_id AND m.case_id=a.case_id AND m.kind='request'
               WHERE a.user_id=local_mail_cases.user_id AND a.case_id=local_mail_cases.id
           )""",
        (user_id, CASE_ID),
    ).rowcount
    if changed:
        _message(db, user_id, "merchant_reply", DESTINATION, BUYER, "Price Adjustment Update",
                 f"We received your request for receipt {RECEIPT} and will process the $200.00 adjustment. "
                 "Settlement is pending.")
    return bool(changed)
