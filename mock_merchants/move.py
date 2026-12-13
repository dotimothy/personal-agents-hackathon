"""Independent merchant records for ending old service and enrolling at the new location."""
import json
import re
from datetime import date
from html import escape
from urllib.parse import parse_qs

from mock_merchants import portal, utility
from fastapi import HTTPException, Request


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
        providers = {"internet":"Demo Internet", "electricity":"River City Electric"}
        lines = "".join(f'<li><div><b>{providers[service]}</b><small>{service.title()} · '
                        f'{"End old service" if ending else rates[service]}</small></div></li>'
                        for service in order["services"].split(","))
        fields = "".join(f'<input type="hidden" name="{k}" value="{escape(v, quote=True)}">' for k,v in order.items())
        form = '' if scheduled else (f'<form method="post" action="/move/submit">{fields}'
                 f'<input type="hidden" name="terms" value="{signature(order)}"><button>{button}</button></form>')
        state = "Scheduled" if scheduled else "Review"
        location = "Current Demo Home" if ending else order["address"]
        receipt = "Order Confirmation" if scheduled else "Service Order"
        summary = (f"The merchant has scheduled the requested changes for {portal.day(order['date'])}."
                   if scheduled else "Review the service location, affected accounts and effective date before submitting.")
        rows = (portal.field("Service Location", location) + portal.field("Effective Date", portal.day(order["date"]))
                + portal.field("Cancellation Fee" if ending else "Setup Fee", "$0.00"))
        terms = ("Billing for the listed services ends on the scheduled date." if ending else
                 "Electricity is billed by usage. Internet is billed at the monthly rate shown.")
        content = f'''<output id="order-state" data-state="{state}" data-order="{order["order"]}"></output>
            <ul class="service-list">{lines}</ul><dl>{rows}</dl>
            <details><summary>Billing Terms</summary><p>{terms}</p></details><div class="actions">{form}</div>'''
        if ending:
            history = {s: utility.bills(s) for s in order["services"].split(",")}
            if all(history.values()):
                total = sum(int(bills[0]["amount_cents"]) for bills in history.values())
                details = "".join(portal.field(utility.MERCHANTS[s], portal.money(int(bills[0]["amount_cents"])))
                                  for s, bills in history.items())
                content = f"<h2>{receipt}</h2><dl>{details}</dl>" + content
                return utility.render("Residential Service Center", title + (" Receipt" if scheduled else ""),
                                      summary, "Estimated Monthly Cost Avoided" if scheduled else "Current Monthly Cost",
                                      portal.money(total), "Based on the latest bill for each old service. Replacement costs are separate.",
                                      content, utility.compare(history.get("electricity", [])))
        return portal.render("utilities", title if not scheduled else title + " Receipt", summary,
                             "Residential Services", "Service Location", location,
                             "Service ends" if ending else "Replacement service", receipt, state, content, confirmed=scheduled)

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
