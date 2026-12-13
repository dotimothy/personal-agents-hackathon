"""Independent merchant records for ending old service and enrolling at the new location."""
import json
import re
from datetime import date
from html import escape
from urllib.parse import parse_qs

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse


def install(app, database, signature):
    def params(values):
        order = {k: values.get(k, "") for k in ("order", "address", "date", "services", "action")}
        if (not re.fullmatch("[a-f0-9]{32}", order["order"]) or order["address"] != ("Current Demo Home" if order["action"] == "end" else "San José, California")
                or order["services"] not in {"internet", "electricity", "electricity,internet"}
                or order["action"] not in {"end", "start"}):
            raise HTTPException(422, "Invalid move order")
        try:
            date.fromisoformat(order["date"])
        except ValueError:
            raise HTTPException(422, "Invalid effective date")
        return order

    def view(order, scheduled=False):
        ending = order["action"] == "end"
        title = "Old Service Cancellation" if ending else "New Service Enrollment"
        button = "Cancel Old Services" if ending else "Enroll New Services"
        rates = {"internet": "$69.99/month", "electricity": "$0.25/kWh"}
        lines = "".join(f"<li>{service.title()} — " + ("end old billing" if ending else rates[service]) + "</li>"
                        for service in order["services"].split(","))
        fields = "".join(f'<input type="hidden" name="{k}" value="{escape(v, quote=True)}">' for k,v in order.items())
        form = '' if scheduled else (f'<form method="post" action="/move/submit">{fields}'
                 f'<input type="hidden" name="terms" value="{signature(order)}"><button>{button}</button></form>')
        state = "Scheduled" if scheduled else "Review"
        location = "Current Demo Home" if ending else order["address"]
        return HTMLResponse(f'''<!doctype html><html><head><title>{title}</title></head>
          <body><main style="font:18px/1.5 system-ui;color:#173f30;padding:28px;background:#faf8ef">
          <b>Recoup Demo Utilities</b><h1>{title}</h1><p>{state} · {escape(location)}</p>
          <p>Effective {escape(order["date"])}. Cancellation and setup fees: $0.</p><ul>{lines}</ul>
          <output id="order-state" data-state="{state}" data-order="{order["order"]}"></output>{form}</main></body></html>''')

    @app.get("/move/review")
    def review(request: Request):
        return view(params(request.query_params))

    @app.post("/move/submit")
    async def submit(request: Request):
        if request.headers.get("origin") != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "Use the merchant review page")
        fields = {k:v[0] for k,v in parse_qs((await request.body()).decode()).items() if len(v)==1}
        order = params(fields)
        if fields.get("terms") != signature(order):
            raise HTTPException(409, "Terms changed")
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS move_changes (order_id TEXT, service TEXT, action TEXT,
                terms TEXT NOT NULL, PRIMARY KEY(order_id, service, action))""")
            for service in order["services"].split(","):
                if order["action"] == "start":
                    old = db.execute("SELECT terms FROM move_changes WHERE order_id=? AND service=? AND action='end'",
                                     (order["order"],service)).fetchone()
                    if not old or json.loads(old[0]) != dict(order,action="end", address="Current Demo Home"):
                        raise HTTPException(409, "Old service end order is unconfirmed")
                db.execute("INSERT OR IGNORE INTO move_changes VALUES(?,?,?,?)",
                           (order["order"],service,order["action"],json.dumps(order,sort_keys=True)))
                if json.loads(db.execute("SELECT terms FROM move_changes WHERE order_id=? AND service=? AND action=?",
                          (order["order"],service,order["action"])).fetchone()[0]) != order:
                    raise HTTPException(409, "Different terms already scheduled")
        return view(order, True)

    @app.get("/move/status")
    def status(request: Request):
        order = params(request.query_params)
        with database() as db:
            table = db.execute("SELECT 1 FROM sqlite_master WHERE name='move_changes'").fetchone()
            rows = db.execute("SELECT service,terms FROM move_changes WHERE order_id=? AND action=?",
                              (order["order"],order["action"])).fetchall() if table else []
            verified = ({r[0] for r in rows} == set(order["services"].split(",")) and
                        all(json.loads(r[1]) == order for r in rows))
        return view(order, verified)
