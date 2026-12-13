"""Server-rendered merchant pages; all assets travel with the permitted HTML response."""
from datetime import date
from html import escape
from pathlib import Path

from fastapi.responses import HTMLResponse

STYLE = Path(__file__).with_name("portal.css").read_text()
BRANDS = {
    "tickets": ("Nightline Tickets", "NL", "Ticket Orders"),
    "gym": ("Demo Fitness", "DF", "Member Services"),
    "utilities": ("Recoup Demo Utilities", "RU", "Home Services"),
    "fiber": ("Demo Internet", "DI", "Residential Plans"),
    "canvas": ("Canvas Studio", "CS", "Workspace Billing"),
    "audio": ("Atlas Audio", "AA", "Listener Account"),
    "receipt": ("Recoup", "RC", "Billing Records"),
}


def money(cents):
    return f"${cents / 100:,.2f}"


def day(value):
    return date.fromisoformat(value).strftime("%b %d, %Y").replace(" 0", " ")


def field(label, value, key=None, raw=None):
    attributes = f' id="{escape(key)}" data-value="{escape(str(raw))}"' if key else ""
    return f'<div class="row"><dt>{escape(label)}</dt><dd{attributes}>{escape(str(value))}</dd></div>'


def render(brand, title, subtitle, cover, metric_label, metric, note, heading, status, content, *, confirmed=False, merchant=None):
    name, initials, area = BRANDS[brand]
    if merchant:
        name = escape(merchant)
        initials = escape("".join(word[0] for word in merchant.split()[:2]))
        area = "Billing Records"
    return HTMLResponse(f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)} | {name}</title>
    <style>{STYLE}</style></head><body class="{brand}">
    <header class="topbar"><div class="bar"><div class="brand"><span class="emblem" aria-hidden="true">{initials}</span>{name}</div>
    <span class="context">{area}</span></div></header>
    <main class="wrap"><p class="crumb">{area}<span aria-hidden="true">/</span>{escape(heading)}</p>
    <h1>{escape(title)}</h1><p class="sub">{escape(subtitle)}</p>
    <div class="layout"><aside class="identity"><div class="cover"><strong>{escape(cover)}</strong></div>
    <div class="identity-inner"><p class="eyebrow">{escape(metric_label)}</p><p class="amount">{escape(metric)}</p>
    <p class="note">{escape(note)}</p></div></aside>
    <section class="sheet"><div class="sheet-head"><h2>{escape(heading)}</h2>
    <span class="status {'confirmed' if confirmed else ''}">{escape(status)}</span></div>{content}</section></div>
    <footer>Recoup Demo · Synthetic Merchant Account</footer></main></body></html>''',
    headers={"Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"})
