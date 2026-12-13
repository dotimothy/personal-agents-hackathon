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


def recurring_charges(db, user_id, as_of):
    """Find recent monthly charges within one account and currency."""
    rows = db.execute("""
        SELECT account_id, merchant, amount_cents, posted_on FROM transactions
        WHERE user_id=? AND currency='USD' AND amount_cents>0 AND posted_on BETWEEN date(?, '-100 days') AND ?
        ORDER BY account_id, merchant, posted_on DESC, source_id DESC
    """, (user_id, as_of.isoformat(), as_of.isoformat()))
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
