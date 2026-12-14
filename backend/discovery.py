"""Ingest the bundled ledger and identify the recurring Demo Fitness charge."""

import csv
from datetime import date
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "demo_transactions.csv"


def import_demo_transactions(db, user_id):
    db.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            source_id TEXT NOT NULL, user_id TEXT NOT NULL, account_id TEXT NOT NULL,
            merchant TEXT NOT NULL, posted_on TEXT NOT NULL,
            amount_cents INTEGER NOT NULL, currency TEXT NOT NULL,
            PRIMARY KEY(user_id, source_id)
        )
    """)
    with FIXTURE.open(newline="", encoding="utf-8") as source:
        for charge in csv.DictReader(source):
            db.execute("""
                INSERT INTO transactions
                    (source_id,user_id,account_id,merchant,posted_on,amount_cents,currency)
                VALUES (:source_id,:user_id,:account_id,:merchant,:posted_on,:amount_cents,:currency)
                ON CONFLICT(user_id,source_id) DO NOTHING
            """, dict(charge, user_id=user_id, amount_cents=int(charge["amount_cents"])))


def transactions(db, user_id, limit=-1):
    return db.execute("""SELECT * FROM transactions WHERE user_id=?
                         ORDER BY posted_on DESC, source_id DESC LIMIT ?""", (user_id, limit))


def largest_transactions(rows):
    """Rank the demo's posted charges by amount, then date and source for ties."""
    return sorted(rows, key=lambda r: (r["amount_cents"], r["posted_on"], r["source_id"]), reverse=True)[:10]


def billed_transaction(db, user_id, account, merchant, cents, *, as_of, posted_on=None):
    row = db.execute("""SELECT source_id FROM transactions
        WHERE user_id=? AND account_id=? AND merchant=? AND amount_cents=? AND currency='USD'
          AND posted_on<=? AND posted_on=COALESCE(?, posted_on)
        ORDER BY posted_on DESC, source_id DESC LIMIT 1""",
        (user_id, account, merchant, cents, as_of, posted_on)).fetchone()
    return row[0] if row else None


def gym_recurrence(db, user_id):
    charges = db.execute("""
        SELECT source_id, posted_on, amount_cents FROM transactions
        WHERE user_id=? AND account_id='demo_checking' AND merchant='Demo Fitness' AND currency='USD'
        ORDER BY posted_on DESC, source_id DESC LIMIT 3
    """, (user_id,)).fetchall()
    if len(charges) != 3 or len({row["amount_cents"] for row in charges}) != 1:
        return []
    dates = [date.fromisoformat(row["posted_on"]) for row in charges]
    intervals = [(newer - older).days for newer, older in zip(dates, dates[1:])]
    return list(reversed(charges)) if all(27 <= days <= 32 for days in intervals) else []


def charge_rows(db, user_id, as_of):
    return [tuple(row) for row in db.execute("""
        SELECT account_id, merchant, amount_cents, posted_on FROM transactions
        WHERE user_id=? AND currency='USD' AND amount_cents>0 AND posted_on BETWEEN date(?, '-100 days') AND ?
        ORDER BY account_id, merchant, posted_on DESC, source_id DESC
    """, (user_id, as_of.isoformat(), as_of.isoformat()))]


def recurring_charges(db, user_id, as_of):
    return monthly_payments(charge_rows(db, user_id, as_of), as_of)


def monthly_payments(rows, as_of):
    """Rows are ordered by account, merchant and latest posting first."""
    groups = {}
    for account, merchant, cents, posted in rows:
        groups.setdefault((account, merchant), []).append((cents, date.fromisoformat(posted)))
    result = []
    for (account, merchant), charges in groups.items():
        recent = charges[:3]
        if len(recent) < 3 or (as_of - recent[0][1]).days > 32:
            continue
        if len({cents for cents, _ in recent}) != 1:
            continue
        if all(27 <= (a[1] - b[1]).days <= 32 for a, b in zip(recent, recent[1:])):
            result.append(dict(account_id=account, merchant=merchant, monthly_cents=recent[0][0]))
    return result


if __name__ == "__main__":
    import json
    import sys

    payload = json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps(monthly_payments(payload["rows"], date.fromisoformat(payload["as_of"]))))
