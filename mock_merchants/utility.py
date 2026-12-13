"""Residential service account and electric statements for the synthetic utility."""
import csv
import json
from html import escape
from pathlib import Path
from urllib.parse import quote

from fastapi.responses import HTMLResponse

from mock_merchants import portal

LEDGER = Path(__file__).resolve().parents[1] / "data/demo_transactions.csv"
MERCHANTS = {"electricity": "River City Electric", "internet": "Demo Internet"}
STYLE = Path(__file__).with_name("utility.css").read_text()


def bills(service):
    with LEDGER.open(newline="", encoding="utf-8") as source:
        rows = [r for r in csv.DictReader(source) if r["merchant"] == MERCHANTS[service]
                and r["account_id"] == "demo_checking" and r["currency"] == "USD" and int(r["amount_cents"]) > 0]
    return sorted(rows, key=lambda r: r["posted_on"], reverse=True)


def compare(rows, selected=None):
    if not rows:
        return ""
    maximum = max(int(r["amount_cents"]) for r in rows)
    bars = []
    for row in reversed(rows):
        cents = int(row["amount_cents"])
        bar = 100 * cents // maximum
        current = ' aria-current="page"' if row["source_id"] == selected else ""
        bars.append(f'<li><a href="/transactions/{quote(row["source_id"])}"{current}>'
                    f'<span>{portal.day(row["posted_on"])}</span><i aria-hidden="true"><i style="width:{bar}%"></i></i>'
                    f'<strong>{portal.money(cents)}</strong></a></li>')
    return '<section id="history"><h2>Billing History</h2><ul class="history">' + "".join(bars) + '</ul></section>'


def render(name, title, intro, metric_label, metric, note, content, history=""):
    history_link = '<a href="#history">Billing History</a>' if history else ""
    return HTMLResponse(f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)} | {escape(name)}</title>
    <style>{portal.STYLE}{STYLE}</style></head><body class="utility-account">
    <header><div class="utility-bar"><b><i aria-hidden="true">ϟ</i>{escape(name)}</b><span>Residential Account</span></div>
    <nav aria-label="Account Navigation"><div><a href="#account">Account Summary</a>{history_link}<a href="#details">Service Details</a></div></nav></header>
    <main id="account"><p class="section-label">Residential Services / Current Demo Home</p>
    <h1>{escape(title)}</h1><p class="sub">{escape(intro)}</p><div class="utility-grid">
    <aside class="summary"><span>{escape(metric_label)}</span><strong>{escape(metric)}</strong><p>{escape(note)}</p></aside>
    <div class="utility-panels"><section id="details">{content}</section>{history}</div></div>
    <footer>Recoup Demo · Synthetic Residential Account</footer></main></body></html>''',
    headers={"Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"})


def statement(charge, db):
    amount = portal.money(int(charge["amount_cents"]))
    date = portal.day(charge["posted_on"])
    rows = bills("electricity")
    stop = None
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='move_changes'").fetchone():
        stop = db.execute("""SELECT terms FROM move_changes WHERE service='electricity' AND action='end'
            ORDER BY rowid DESC LIMIT 1""").fetchone()
    fields = [("Service Address", "Current Demo Home"), ("Service", "Residential Electricity"),
              ("Payment Posted", date), ("Payment Account", "Demo Checking"), ("Amount Paid", amount)]
    if stop:
        fields.append(("Service Stop Date", portal.day(json.loads(stop[0])["date"])))
        if rows:
            fields.append(("Estimated Monthly Cost Avoided After Stop", portal.money(int(rows[0]["amount_cents"]))))
    html = '<h2>Statement Details</h2><dl>' + "".join(portal.field(*f) for f in fields) + '</dl>'
    if stop:
        html += '<p class="bill-note">Estimate uses the latest posted bill at this address. Replacement electricity is billed separately.</p>'
    html += '<div class="actions"><a href="/?view=transactions">Back To Transactions</a></div>'
    return render(MERCHANTS["electricity"], "Electricity Bill", f"Payment posted {date}.",
                  "Statement Payment", amount, "Paid from Demo Checking", html, compare(rows,charge["source_id"]))
