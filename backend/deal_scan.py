"""Read-only financial discovery using dated synthetic merchant and attendance records."""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from backend import store

DEMO_DATE = date(2026, 12, 13)  # All attendance days are closed through this date.
FIXTURE = Path(__file__).resolve().parents[1] / "data" / "auto_demo.json"
THRESHOLD = 60
GYM = "Demo Fitness"
INTERNET = "Demo Internet"


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS auto_discovery (
        user_id TEXT PRIMARY KEY, snapshot TEXT NOT NULL
    )""")


def empty_usage(reason, as_of=""):
    return dict(eligible=False, merchant=GYM, account_id=store.ACCOUNT, unused_days=0,
                threshold_days=THRESHOLD, as_of=as_of, evidence=reason, simulation=True)


def gym_usage(record):
    as_of = DEMO_DATE.isoformat()
    unavailable = empty_usage("A complete, current attendance register for this membership is unavailable.", as_of)
    if (not isinstance(record, dict) or record.get("merchant") != GYM or record.get("account_id") != store.ACCOUNT
            or record.get("complete") is not True or record.get("missing_days") != []
            or record.get("coverage_end") != as_of or record.get("exported_on") != as_of
            or not record.get("source_id") or not isinstance(record.get("visits"), list)):
        return unavailable
    try:
        start = date.fromisoformat(record["coverage_start"])
        visits = [date.fromisoformat(day) for day in record["visits"]]
    except (KeyError, TypeError, ValueError):
        return unavailable
    if start > DEMO_DATE or any(day < start or day > DEMO_DATE for day in visits):
        return unavailable
    last_visit = max(visits) if visits else None
    unused = (DEMO_DATE - last_visit).days if last_visit else (DEMO_DATE - start).days + 1
    observed = f"Last recorded visit {last_visit}." if last_visit else "No visits within this coverage period."
    evidence = (f"Synthetic attendance register {record['source_id']} covers every day from {start} "
                f"through {as_of}. {observed} {unused} consecutive completed days without attendance.")
    return dict(eligible=unused >= THRESHOLD, merchant=GYM, account_id=store.ACCOUNT, unused_days=unused,
                threshold_days=THRESHOLD, as_of=as_of, evidence=evidence, simulation=True)


def monthly_price(plan):
    costs = [plan.get(key) for key in ("base_monthly_cents", "monthly_fees_cents", "monthly_taxes_cents")]
    if any(type(value) is not int or value < 0 for value in costs):
        raise ValueError("Missing or invalid pricing components")
    return sum(costs)


def comparable(current, offer, address_id):
    horizon = DEMO_DATE.replace(year=DEMO_DATE.year + 1) - timedelta(days=1)
    for plan in (current, offer):
        if (plan["currency"] != "USD" or plan["address_id"] != address_id or not plan["source_id"]
                or date.fromisoformat(plan["effective_on"]) > DEMO_DATE
                or date.fromisoformat(plan["price_guaranteed_through"]) < horizon):
            return False
        for field in ("download_mbps", "upload_mbps"):
            if type(plan[field]) is not int or plan[field] <= 0:
                return False
        # The fixture catalog only attests these residential service terms.
        if plan["service"] != "Residential Fiber" or plan["data_allowance"] != "unlimited":
            return False
        if type(plan["contract_months"]) is not int or plan["contract_months"] != 0:
            return False
    return all(current[key] == offer[key] for key in ("service", "download_mbps", "upload_mbps", "data_allowance"))


def internet_deals(record):
    if not isinstance(record, dict):
        return []
    try:
        current, offer = record["current"], record["offer"]
        if not isinstance(current, dict) or not isinstance(offer, dict):
            return []
        if (not record["merchant"] or not record["account_id"] or not record["address_id"]
                or record["published_on"] != DEMO_DATE.isoformat()
                or offer["eligible_for_existing_account"] is not True
                or not comparable(current, offer, record["address_id"])):
            return []
        fees = (current["exit_fee_cents"], offer["setup_fee_cents"], offer["exit_fee_cents"])
        if any(type(fee) is not int or fee < 0 for fee in fees) or offer["exit_fee_cents"] > current["exit_fee_cents"]:
            return []
        switching_cost = current["exit_fee_cents"] + offer["setup_fee_cents"]
        old_price, new_price = monthly_price(current), monthly_price(offer)
    except (KeyError, TypeError, ValueError):
        return []
    savings = 12 * (old_price - new_price) - switching_cost
    if savings <= 0:
        return []
    evidence = (f"Synthetic statement {current['source_id']} and offer {offer['source_id']} both list "
                f"{current['download_mbps']}/{current['upload_mbps']} Mbps {current['service']}, "
                f"{current['data_allowance']} data and month-to-month terms at the same address. "
                f"Monthly totals include fees and taxes. Pricing covers the next twelve months from {DEMO_DATE}. "
                f"First-year savings include ${switching_cost / 100:.2f} in one-time switching costs.")
    return [dict(id="equivalent_internet", merchant=record["merchant"], account_id=record["account_id"],
                 title="Compare Internet Plans", current_monthly_cents=old_price, offer_monthly_cents=new_price,
                 estimated_annual_savings_cents=savings, currency="USD", one_time_cost_cents=switching_cost,
                 as_of=DEMO_DATE.isoformat(), evidence=evidence, simulation=True)]


def latest(db, user_id):
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='auto_discovery'").fetchone()
    if exists:
        row = db.execute("SELECT snapshot FROM auto_discovery WHERE user_id=?", (user_id,)).fetchone()
        if row:
            return json.loads(row[0])
    return {"deals": [], "usage": empty_usage("Run a discovery scan to check the synthetic attendance register.")}


def preview(user_id, offer=None, subscriptions=None):
    with FIXTURE.open(encoding="utf-8") as data:
        fixture = json.load(data)
    if fixture.get("user_id") != user_id:
        fixture = {}
    if offer is not None and "internet" in fixture:
        fixture["internet"]["offer"] = offer
    snapshot = {"deals": internet_deals(fixture.get("internet")), "usage": gym_usage(fixture.get("attendance"))}
    if subscriptions is not None:
        billed = {(sub["merchant"], sub["monthly_cents"]) for sub in subscriptions}
        snapshot["deals"] = [d for d in snapshot["deals"] if (d["merchant"], d["current_monthly_cents"]) in billed]
    return snapshot


def scan(db: sqlite3.Connection, user_id: str, offer=None, subscriptions=None):
    initialize(db)
    snapshot = preview(user_id, offer, subscriptions)
    db.execute("""INSERT INTO auto_discovery(user_id,snapshot) VALUES(?,?)
        ON CONFLICT(user_id) DO UPDATE SET snapshot=excluded.snapshot
        WHERE auto_discovery.snapshot != excluded.snapshot""", (user_id, json.dumps(snapshot, sort_keys=True)))
    return snapshot
