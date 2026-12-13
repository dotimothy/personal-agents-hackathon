"""Drive a fresh demo through the dashboard and verify the persisted result."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from serve import LOCAL_HTTP, ROOT, stop, wait_ready


def ports():
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(3)]
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        return [str(sock.getsockname()[1]) for sock in sockets]


def get(url):
    with LOCAL_HTTP.open(url, timeout=5) as response:
        return json.load(response)


def exercise_auto(page, base):
    page.get_by_role("button", name="Settings", exact=True).click()
    scan = page.get_by_role("checkbox", name="Enable Automatic Scans")
    cancel = page.get_by_role("checkbox", name="Allow Fee-Free Gym Cancellation")
    save = page.get_by_role("button", name="Save Permissions", exact=True)
    expect(scan).not_to_be_checked()
    scan.check()
    save.click()
    expect(page.get_by_test_id("plan-deals")).to_contain_text("$240", timeout=20000)
    assert get(base + "/api/dashboard")["estimated_annual_savings_cents"] == 0
    expect(page.get_by_text("Cedar Cloud Storage", exact=True)).to_be_visible()
    assert get(base + "/api/auto-mode")["usage"]["eligible"]
    expect(cancel).to_be_enabled()
    cancel.check()
    save.click()
    end = time.monotonic() + 30
    while True:
        dashboard = get(base + "/api/dashboard")
        gym = dashboard["missions"][0]
        if gym["status"] == "completed":
            break
        assert gym["status"] not in {"paused", "failed", "rejected"}, gym
        assert time.monotonic() < end, gym
        time.sleep(0.25)
    assert gym["attempt_count"] == 1
    assert dashboard["estimated_annual_savings_cents"] == 60000
    assert dashboard["verified_recovery_cents"] == 0
    page.get_by_role("button", name="Disable Auto Mode", exact=True).click()
    expect(scan).not_to_be_checked()
    assert not get(base + "/api/auto-mode")["enabled"]
    page.get_by_role("button", name="Game Board", exact=True).click()
    overview = page.locator(".scan-overview")
    expect(overview).to_contain_text("Local offer catalog")
    expect(overview).to_contain_text("Dashboard chat")
    expect(overview).to_contain_text("Local scan event")
    expect(overview).to_contain_text("could save $240.00")
    print("PASS  Scan-only found a $240/year offer. Scoped consent cancelled one unused gym membership, verified $600/year.")


def run(data, false_success, automatic=False):
    web, api, merchant = ports()
    base = f"http://127.0.0.1:{web}"
    env = dict(os.environ, RECOUP_DATA_DIR=str(data), RECOUP_API_PORT=api,
               RECOUP_MERCHANT_PORT=merchant, RECOUP_WEB_PORT=web,
               RECOUP_GYM_FALSE_SUCCESS=str(int(false_success)), RECOUP_GYM_HIDDEN_FEE="0",
               RECOUP_DB_PATH=str(data / "recoup.sqlite3"),
               RECOUP_MERCHANT_DB_PATH=str(data / "merchant.sqlite3"))
    with (data / "run.log").open("w") as log:
        process = subprocess.Popen([sys.executable, str(ROOT / "scripts/serve.py"), "--offline"],
                                   env=env, stdout=log, stderr=log)
        try:
            wait_ready(process, base, data / "run.log")
            with sync_playwright() as playwright:
                with playwright.chromium.launch() as browser:
                    viewport = {"width": 390, "height": 844} if false_success else {"width": 1366, "height": 900}
                    page = browser.new_page(reduced_motion="reduce", viewport=viewport)
                    external = []

                    def local_only(route):
                        if urlsplit(route.request.url).hostname == "127.0.0.1":
                            route.continue_()
                        else:
                            external.append(route.request.url)
                            route.abort()

                    page.route("**/*", local_only)
                    page.goto(base, wait_until="domcontentloaded")
                    approve = page.get_by_role("button", name="Approve Cancellation", exact=True)
                    expect(approve).to_be_enabled(timeout=30000)
                    before = get(base + "/api/dashboard")
                    assert before["estimated_annual_savings_cents"] == before["verified_recovery_cents"] == 0
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    if automatic:
                        exercise_auto(page, base)
                        assert not external, external
                        return
                    if false_success:
                        page.get_by_role("button", name="Message Recoup", exact=True).click()
                        page.get_by_role("dialog").get_by_role("button", name="Approve Cancellation").click()
                        page.get_by_role("button", name="Close", exact=True).click()
                    else:
                        approve.click()
                    end = time.monotonic() + 35
                    while True:
                        dashboard = get(base + "/api/dashboard")
                        mission = dashboard["missions"][0]
                        if mission["status"] == ("paused" if false_success else "completed"):
                            break
                        assert mission["status"] not in {"paused", "failed", "rejected"}, mission
                        assert time.monotonic() < end, mission
                        time.sleep(0.25)
                    annual = 0 if false_success else 60000
                    expect(page.get_by_test_id("annual-savings")).to_have_text(f"${annual / 100:,.2f}", timeout=10000)
                    assert dashboard["estimated_annual_savings_cents"] == annual
                    assert dashboard["verified_recovery_cents"] == 0
                    evidence = get(base + f"/api/missions/{mission['id']}/evidence")
                    observed = "active" if false_success else "cancelled"
                    assert observed in evidence[-1]["observed_state"].lower(), evidence
                    assert bool(evidence[-1]["confirmation_reference"]) == (not false_success)
                    page.get_by_role("button", name="View Evidence").click()
                    expect(page.get_by_role("dialog")).to_contain_text(evidence[-1]["observed_state"])
                    page.get_by_role("button", name="Close", exact=True).click()
                    page.get_by_role("button", name="Message Recoup", exact=True).click()
                    page.get_by_role("textbox", name="Message", exact=True).fill("How much have you saved me?")
                    page.get_by_role("button", name="Send Message").click()
                    expect(page.get_by_role("log")).to_contain_text(f"${annual / 100:.2f} in annual savings")
                    if not false_success:
                        page.get_by_role("textbox", name="Message", exact=True).fill("Which card should I use for a $1,499 laptop?")
                        page.get_by_role("button", name="Send Message").click()
                        expect(page.get_by_role("log")).to_contain_text("$52.46")
                        page.get_by_role("button", name="Close", exact=True).click()
                        page.get_by_role("button", name="My Cards", exact=True).click()
                        page.get_by_label("Purchase Amount (USD)", exact=True).fill("1499")
                        page.get_by_role("combobox", name="Purchase Category").select_option("electronics")
                        page.get_by_role("button", name="Compare Cards", exact=True).click()
                        expect(page.get_by_test_id("reward-ranking")).to_contain_text("$74.95")
                        expect(page.get_by_test_id("incremental-reward")).to_contain_text("$52.46")
                        expect(page.get_by_role("button", name="Compare Cards", exact=True)).to_be_enabled()
                        assert len(get(base + "/api/rewards/history")) == 2
                        totals = get(base + "/api/dashboard")
                        assert totals["potential_rewards_cents"] == 7495
                        assert totals["estimated_annual_savings_cents"] == annual
                        assert totals["verified_recovery_cents"] == totals["rewards_earned_cents"] == 0
                        print("PASS  My Cards and chat compared the same wallet. Estimated $74.95, additional $52.46, earned $0.")
                    if false_success:
                        page.get_by_role("button", name="Close", exact=True).click()
                    page.get_by_role("button", name="Inbox", exact=True).click()
                    approve_mail = page.get_by_role("button", name="Approve And Send Request", exact=True)
                    expect(approve_mail).to_be_enabled()
                    assert len(get(base + "/api/mail")["messages"]) == 1
                    approve_mail.click()
                    expect(page.get_by_text("Price Adjustment Update", exact=True)).to_be_visible(timeout=15000)
                    mail = get(base + "/api/mail")
                    assert mail["refund"]["status"] == "merchant_promised"
                    assert [m["direction"] for m in mail["messages"]] == ["inbound", "outbound", "inbound"]
                    assert get(base + "/api/dashboard")["verified_recovery_cents"] == 0
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    print("PASS  Local inbox retained receipt, approved request and merchant reply. Recovered cash $0.")
                    page.get_by_role("button", name="Transactions", exact=True).click()
                    table = page.get_by_role("table")
                    expect(table.get_by_role("row").filter(has_text="Demo Internet")).to_have_count(3)
                    expect(table.get_by_role("row").filter(has_text="Demo Electronics")).to_contain_text("$1,499.00")
                    assert not external, f"Dashboard requested external URLs: {external}"
            print(f"PASS  Merchant readback {observed}, mission {mission['status']}, annual savings ${annual // 100}, recovered cash $0.")
        finally:
            stop(process)


if __name__ == "__main__":
    for false_success, automatic in [(False, False), (True, False), (False, True)]:
        with TemporaryDirectory(prefix="recoup-smoke-") as temp:
            data = Path(temp)
            try:
                run(data, false_success, automatic)
            except Exception:
                for path in sorted(data.glob("*.log")):
                    print(f"{path.name}\n{path.read_text()[-2000:]}", file=sys.stderr)
                raise
