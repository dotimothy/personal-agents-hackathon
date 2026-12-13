"""Connect an ephemeral Notte browser to just the controlled merchant form."""
import http.client
import re
from contextlib import contextmanager
from urllib.parse import urlencode, urlsplit

from playwright.sync_api import sync_playwright


@contextmanager
def page(key, port, entry="/gym"):
    # Only relay pages needed by this merchant workflow.
    origin = "https://recoup-merchant.invalid"
    permitted = {("GET", "/gym"), ("GET", "/gym/review"), ("POST", "/gym/cancel")}
    if entry.startswith("/move/review?"):
        permitted = {("GET", entry), ("POST", "/move/submit")}
    if re.fullmatch(r"/trials/[a-z0-9_]+", entry):
        permitted = {("GET", entry), ("GET", entry+"/review"), ("POST", entry+"/cancel")}
    receipt = re.fullmatch(r"/transactions/([a-z0-9_]+)\?agent=true", entry)
    if receipt:
        permitted = {("GET", entry)}
        key_id = receipt.group(1)
        if key_id == "demo_john_summit":
            permitted.update({("GET", "/ticket/review"), ("POST", "/ticket/cancel")})
        if key_id.startswith("trial_"):
            trial = "/trials/" + key_id
            permitted.update({("GET", trial), ("GET", trial+"/review"), ("POST", trial+"/cancel")})
    if entry == "/ticket/order?agent=true":
        permitted = {("GET", entry), ("GET", "/ticket/review"), ("POST", "/ticket/cancel")}
    submitted = False

    def relay(route):
        nonlocal submitted
        req = route.request
        parsed = urlsplit(req.url)
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        if req.url != origin + path or (req.method, path) not in permitted or (req.method == "POST" and submitted):
            return route.abort()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            if req.method == "POST":
                submitted = True
            conn.request(req.method, path, body=req.post_data_buffer, headers={
                "Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/x-www-form-urlencoded"})
            response = conn.getresponse()
            route.fulfill(status=response.status, body=response.read(), headers={
                "Content-Type": "text/html; charset=utf-8",
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"})
        finally:
            conn.close()

    with sync_playwright() as engine:
        options = urlencode({"token": key, "max_duration_minutes": 3, "idle_timeout_minutes": 2})
        browser = engine.chromium.connect_over_cdp("wss://api.notte.cc/sessions/connect?" + options, timeout=15000)
        try:
            tab = browser.contexts[0].pages[0]
            tab.set_default_timeout(12000)
            tab.route("**/*", relay)
            response = tab.goto(origin + entry)
            if not response or not response.ok:
                raise RuntimeError("Merchant page unavailable")
            yield tab
        finally:
            browser.close()
