"""Merchant receipts for the transactions in the synthetic checking ledger."""
import csv
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException

from mock_merchants import portal, ticket, utility

LEDGER = Path(__file__).resolve().parents[1] / "data/demo_transactions.csv"
# Transaction descriptions printed on the issuing merchant's receipt.
DESCRIPTIONS = {
    "Neighborhood Market": "Grocery Purchase",
    "Maple Street Cafe": "Cafe Purchase",
    "Harbor Streaming": "Streaming Subscription",
    "River City Electric": "Electricity Bill",
    "Demo Fitness": "Gym Membership",
    "Cedar Cloud Storage": "Cloud Storage Subscription",
    "Oak Street Diner": "Restaurant Purchase",
    "Demo Internet": "Internet Bill",
    "City Transit": "Transit Fare",
    "Demo Electronics": "Electronics Purchase",
    "Corner Books": "Book Purchase",
    "Canvas Studio": "Workspace Trial",
    "Atlas Audio": "Audio Trial",
}
THEMES = {"Demo Fitness": "gym", "Canvas Studio": "canvas", "Atlas Audio": "audio",
          "Demo Internet": "fiber", "River City Electric": "utilities"}


def receipt(source_id, db, agent=False):
    with LEDGER.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    charge = next((row for row in rows if row["source_id"] == source_id), None)
    if not charge:
        raise HTTPException(404, "Transaction not found")
    merchant = charge["merchant"]
    if source_id == ticket.SOURCE:
        return ticket.view(db, stage="agent" if agent else "order")
    if merchant == utility.MERCHANTS["electricity"]:
        return utility.statement(charge, db)
    amount = portal.money(int(charge["amount_cents"]))
    date = portal.day(charge["posted_on"])
    description = DESCRIPTIONS.get(merchant, "Merchant Charge")
    details = [("Merchant", merchant), ("Description", description), ("Date Posted", date),
               ("Payment Account", charge["account_id"].replace("_", " ").title()),
               ("Currency", charge["currency"]), ("Total Charged", amount)]
    links = []
    trial = db.execute("SELECT * FROM trial_accounts WHERE source_id=?", (source_id,)).fetchone()
    if trial:
        active = trial["status"] == "active"
        details.extend([("Trial End Date", portal.day(trial["ends_on"])),
                        ("Monthly Renewal Price", portal.money(trial["monthly_cents"])),
                        ("Automatic Renewal", "On" if active else "Off")])
        if agent:
            links.append(f'<a class="cta" href="/trials/{quote(source_id)}">Open Subscription</a>')
    if merchant == "Demo Internet":
        links.append('<a href="/offers/internet">View Internet Offer</a>')
    previous = sorted((row for row in rows if row["merchant"] == merchant
                       and row["posted_on"] < charge["posted_on"]), key=lambda row: row["posted_on"], reverse=True)
    history = ""
    if previous:
        items = "".join(f'<li><a href="/transactions/{quote(row["source_id"])}">{portal.day(row["posted_on"])}'
                        f' · {portal.money(int(row["amount_cents"]))}</a></li>' for row in previous)
        history = f'<details><summary>Earlier Transactions With This Merchant</summary><ul>{items}</ul></details>'
    if not agent:
        links.append('<a href="/?view=transactions">Back To Transactions</a>')
    content = "<dl>" + "".join(portal.field(*field) for field in details) + "</dl>" + history
    content += '<div class="actions">' + "".join(links) + "</div>"
    return portal.render(THEMES.get(merchant, "receipt"), description, f"{merchant} · {date}", description,
                         "Total Charged", amount, f"Posted to your account on {date}.", "Transaction Details",
                         "Posted", content, merchant=merchant)
