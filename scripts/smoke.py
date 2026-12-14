"""Drive a fresh demo through the dashboard and verify the persisted result."""

from contextlib import ExitStack
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.parse import urlsplit
from unittest.mock import patch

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


def navigate(page, view):
    tab = page.get_by_role("navigation").get_by_role("button", name=view, exact=True)
    if not tab.count():
        page.get_by_role("button", name="More", exact=True).click()
    tab.click()


def check_design_labels(page):
    """Check displayed interface copy with the bundled synthetic records."""
    selectors = "h1,h2,h3,h4,button,nav a,label,th,dt,.status,.mode,.agent-state,[aria-label]"
    labels = page.locator(selectors).evaluate_all("""elements => elements.flatMap(el => {
        if (!el.getClientRects().length) return [];
        const copy = el.cloneNode(true);
        copy.querySelectorAll('svg, input, select, textarea').forEach(child => child.remove());
        const text = el.matches('h1,h2,h3,h4,button,nav a,label,th,dt,.status,.mode,.agent-state')
            ? copy.textContent : '';
        return [text, el.getAttribute('aria-label')].filter(Boolean);
    })""")
    for text in labels:
        for word in re.findall(r"[A-Za-z]+(?:['’][A-Za-z]+)*", text):
            assert word == "smol" or any(char.isupper() for char in word), f"Expected title case in interface label {text.strip()!r}"


def navigate_view(page, view):
    exit_map = page.get_by_role("button", name="Exit Full Screen")
    if exit_map.is_visible():
        exit_map.click()
    nav = page.get_by_role("navigation", name="Main Navigation", exact=True)
    destination = nav.get_by_role("button", name=view, exact=True)
    if not destination.is_visible():
        nav.get_by_role("button", name="More", exact=True).click()
        destination = page.get_by_role("navigation", name="More Navigation").get_by_role("button", name=view, exact=True)
    destination.click()


def check_mobile_layout(page):
    nav = page.get_by_role("navigation", name="Main Navigation", exact=True)
    expect(page.locator(".rail-toggle")).to_be_hidden()
    expect(nav.get_by_role("button", name="Saving Board")).to_have_attribute("aria-current", "page")
    assert nav.get_by_role("button", name="Message Recoup").bounding_box()["height"] >= 44
    board = page.get_by_role("region", name="Saving Board", exact=True)
    assert board.get_by_role("button", name="Save Money", exact=True).bounding_box()["height"] >= 44
    assert board.locator(".meadow").bounding_box()["width"] == board.locator(".board").bounding_box()["width"] - 2
    navigate_view(page, "Settings")
    expect(page.get_by_role("heading", level=1)).to_have_text("Settings")
    navigate_view(page, "Saving Board")
    expect(page.get_by_role("heading", level=1)).to_have_text("Saving Board")


def check_collapsible_sidebar(page):
    rail = page.locator(".rail")
    main = page.get_by_role("main")
    initial_width = main.bounding_box()["width"]
    collapse = rail.get_by_role("button", name="Collapse Sidebar", exact=True)
    expand = rail.get_by_role("button", name="Expand Sidebar", exact=True)
    expect(collapse).to_have_attribute("aria-expanded", "true")
    collapse.press("Space")
    expect(expand).to_have_attribute("aria-expanded", "false")
    assert main.bounding_box()["width"] > initial_width
    navigate_view(page, "Transactions")
    expect(page.get_by_role("heading", level=1)).to_have_text("Transactions")
    page.reload()
    page.get_by_role("button", name="Exit Full Screen").click()
    expect(expand).to_be_visible()
    expand.click()
    expect(collapse).to_be_visible()
    assert main.bounding_box()["width"] == initial_width


def exercise_live_trail(page, db_path):
    sys.path.insert(0, str(ROOT))
    from backend import savings_activity, store

    board = page.get_by_role("region", name="Saving Board", exact=True)
    with patch.dict(os.environ, {"RECOUP_DB_PATH": db_path}):
        with store.database(write=True) as db:
            run_id = savings_activity.start(db, "web", False)
            savings_activity.step(db, run_id, "smol Machines", "running", "Checking the synthetic ledger.")
        expect(board.locator(".board-status-mode")).to_have_text("Live Status")
        expect(board.locator(".explorer-speech span")).to_have_text("I’m checking your transactions.")
        expect(board.locator(".board-flow")).to_contain_text("Checking Transactions")
        expect(board.get_by_role("button", name="Bills", exact=True)).to_have_attribute("aria-current", "location")
        with store.database(write=True) as db:
            savings_activity.step(db, run_id, "smol Machines", "local", "Checked the synthetic ledger.")
            savings_activity.step(db, run_id, "Notte", "retry", "Waiting for another offer lookup.")
        expect(board.locator(".explorer-speech span")).to_have_text("I’m waiting to retry this step.")
        expect(board.locator(".board-flow")).to_contain_text("Awaiting Retry")
        expect(board.get_by_role("button", name="Utility Center", exact=True)).to_have_attribute("aria-current", "location")
        navigate_view(page, "Transactions")
        recent = page.get_by_role("row").filter(has_text="Demo Internet").filter(has_text="2026-12-13")
        earlier = page.get_by_role("row").filter(has_text="Demo Internet").filter(has_text="2026-11-13")
        expect(recent).to_be_visible()
        with store.database(write=True) as db:
            savings_activity.step(db, run_id, "Notte", "running", "Checking the offer.",
                                  transaction_ids=["demo_internet_dec"])
        expect(recent).to_have_attribute("data-transaction-work", "working")
        expect(recent).to_contain_text("Comparing Internet Offers")
        expect(earlier).not_to_have_attribute("data-transaction-work", "working")
        page.get_by_role("button", name="Jump To Activity").click()
        expect(recent).to_be_focused()
        with store.database(write=True) as db:
            savings_activity.finish(db, run_id, [], "Local offer catalog", None)
        expect(recent).not_to_have_attribute("data-transaction-work", "working")
        navigate_view(page, "Saving Board")


def exercise_board_inbox(page, db_path):
    from types import SimpleNamespace
    from backend import store
    from backend.integrations import photon_gateway

    config = SimpleNamespace(project_id="fixture", peer_id="peer", agent_id="agent", space_id="space")
    with patch.dict(os.environ, {"RECOUP_DB_PATH": db_path, "RECOUP_PROVIDERS":"0", "RECOUP_OPENAI_ENABLED":"0"}):
        for index, content in enumerate(("Save me money", "What are my transactions?")):
            photon_gateway.receive(config, dict(message_id=f"local-{index}", event_id=f"event-{index}",
                                               platform="whatsapp", content=content))
            feed = page.get_by_role("region", name="Incoming Messages")
            expect(feed).to_contain_text(content)
            expect(feed).to_contain_text("Received · Waiting For Agent")
            # The dispatcher sends earlier workflow updates before this request’s reply.
            while photon_gateway.deliver_one(config, send=lambda *args: "local-reply"):
                pass
            expect(feed).to_contain_text("Accepted By Photon")
        feed.get_by_role("button", name="Message History").click()
        feed.get_by_role("button", name=re.compile("WhatsApp.*Save me money")).click()
        usage = page.get_by_role("group", name="Sponsor Usage")
        expect(usage.get_by_role("button", name=re.compile("Photon.*Used"))).to_be_visible()
        expect(usage.get_by_role("button", name=re.compile("smol Machines.*Local Fallback"))).to_be_visible()
        expect(usage.locator(".run-unused-provider")).to_contain_text("Primitive")
        page.locator(".map-stop").filter(has_text="smol Machines").click()
        log = page.get_by_role("region", name="Provider Activity")
        log.locator("summary").filter(has_text="Scanned Transactions").click()
        expect(log).to_contain_text("Demo Fitness")
        expect(log).to_contain_text("$50.00")
        feed.get_by_role("button", name="Follow Latest").click()
        expect(feed).to_contain_text("What are my transactions?")
        expect(usage.get_by_role("button", name=re.compile("smol Machines.*No Activity Recorded"))).to_be_visible()
        # A tunnel can leave EventSource open without forwarding any events.
        page.add_init_script("""window.EventSource = class {
            static OPEN = 1;
            readyState = 1;
            close() {}
        };""")
        page.reload(wait_until="domcontentloaded")
        preview = page.locator(".map-message-preview")
        expect(preview).to_contain_text("What are my transactions?")
        preview.click()
        feed.get_by_role("button", name="Message History").click()
        feed.get_by_role("button", name=re.compile("WhatsApp.*Save me money")).click()
        page.get_by_role("button", name="Close Details").click()
        expect(page.locator(".board-status-mode")).to_have_text("Request Replay")
        photon_gateway.receive(config, dict(message_id="buffered-1", event_id="buffered-event-1",
                                           platform="whatsapp", content="How much have you saved me?"))
        expect(preview).to_contain_text("How much have you saved me?")
        expect(preview).to_contain_text("Message Received")
        expect(page.locator('.map-stop[data-live="true"]')).to_have_text("Photon")
        expect(page.locator(".board-status-mode")).to_have_text("Live Status")
        # The dispatcher sends earlier workflow updates before this request’s reply.
        while photon_gateway.deliver_one(config, send=lambda *args: "local-reply"):
            pass
        expect(preview).to_contain_text("Message Answered")
        expect(page.locator(".explorer-speech")).to_contain_text("$")
    print("PASS  Open board followed WhatsApp through receipt and reply, including with a stalled event stream.")


def exercise_clear_chat(page, base):
    page.get_by_role("button", name="Message Recoup", exact=True).click()
    chat = page.get_by_role("dialog")
    clear = chat.get_by_role("button", name="Clear Chat", exact=True)
    clear.click()
    chat.get_by_role("button", name="Keep Chat").click()
    expect(chat.get_by_role("log")).to_contain_text("Save me money")
    clear.click()
    chat.get_by_role("button", name="Clear Local Chat").click()
    expect(chat.get_by_role("log")).to_contain_text("Ask Recoup to find a gym membership")
    expect(chat.get_by_role("log")).not_to_contain_text("Save me money")
    assert get(base + "/api/messages") == []
    page.reload()
    page.get_by_role("button", name="Message Recoup", exact=True).click()
    expect(chat.get_by_role("button", name="Follow Live Run")).to_be_visible()
    expect(clear).to_be_disabled()
    chat.get_by_role("textbox", name="Message", exact=True).fill("Hello")
    chat.get_by_role("button", name="Send Message").click()
    expect(chat.get_by_role("log")).to_contain_text("Hi! What would you like me to look into?")
    chat.get_by_role("button", name="Close", exact=True).click()


def exercise_auto(page, base):
    navigate_view(page, "Settings")
    scan = page.get_by_role("switch", name="Automatic Scans")
    cancel = page.get_by_role("switch", name="Fee-Free Gym Cancellation")
    motion = page.get_by_role("switch", name="Reduce Motion")
    save = page.get_by_role("button", name="Save Permissions", exact=True)
    expect(page.get_by_role("region", name="Appearance")).to_be_visible()
    expect(page.get_by_role("region", name="Demo Environment")).to_be_visible()
    expect(page.get_by_role("region", name="Scan Results")).to_have_count(0)
    motion.focus()
    initial_motion = motion.is_checked()
    motion.press("Space")
    if initial_motion:
        expect(motion).not_to_be_checked()
    else:
        expect(motion).to_be_checked()
    page.reload()
    navigate_view(page, "Settings")
    if initial_motion:
        expect(motion).not_to_be_checked()
    else:
        expect(motion).to_be_checked()
    expect(scan).not_to_be_checked()
    expect(cancel).to_be_disabled()
    scan.check()
    assert not get(base + "/api/auto-mode")["enabled"]
    save.click()
    expect(page.get_by_test_id("auto-status")).to_have_text("Auto Mode On")
    navigate_view(page, "Agent Missions")
    results = page.get_by_role("region", name="Scan Results")
    expect(results.get_by_test_id("plan-deals")).to_contain_text("$240", timeout=20000)
    assert get(base + "/api/dashboard")["estimated_annual_savings_cents"] == 0
    expect(results.get_by_text("Cedar Cloud Storage", exact=True)).to_be_visible()
    assert get(base + "/api/auto-mode")["usage"]["eligible"]
    check_design_labels(page)
    results.get_by_role("button", name="Scan Settings").click()
    expect(page.get_by_role("region", name="Scan Results")).to_have_count(0)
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
    scan.click()
    expect(scan).not_to_be_checked()
    assert not get(base + "/api/auto-mode")["enabled"]
    assert not get(base + "/api/auto-mode")["allow_gym_cancel"]
    navigate_view(page, "Saving Board")
    overview = page.locator(".scan-overview")
    expect(overview).to_contain_text("Local Offer Catalog")
    expect(overview).to_contain_text("Dashboard Chat")
    expect(overview).to_contain_text("Local Scan Event")
    expect(overview).to_contain_text("could save $240.00")
    print("PASS  Scan-only found a $240/year offer. Scoped consent cancelled one unused gym membership, verified $600/year.")


def run(data, false_success, automatic=False):
    web, api, merchant = ports()
    base = f"http://127.0.0.1:{web}"
    env = dict(os.environ, RECOUP_DEMO_AUTO_APPROVE="0", RECOUP_DATA_DIR=str(data), RECOUP_API_PORT=api,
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
                    if false_success:
                        page.add_init_script("""{
                            const getContext = HTMLCanvasElement.prototype.getContext;
                            HTMLCanvasElement.prototype.getContext = function(type, ...options) {
                                return type === 'webgl2' ? null : getContext.call(this, type, ...options);
                            };
                        }""")
                    external = []

                    def local_only(route):
                        if urlsplit(route.request.url).hostname == "127.0.0.1":
                            route.continue_()
                        else:
                            external.append(route.request.url)
                            route.abort()

                    page.route("**/*", local_only)
                    animated_splash = not false_success and not automatic
                    if animated_splash:
                        page.emulate_media(reduced_motion="no-preference")
                    page.goto(base, wait_until="domcontentloaded")
                    splash = page.get_by_role("dialog", name="Welcome To Recoup")
                    expect(splash).to_be_visible()
                    expect(splash.locator(".splash-coin").first).to_have_css(
                        "animation-name", "splash-coin-drop" if animated_splash else "none"
                    )
                    enter = splash.get_by_role("button", name="Enter Saving Board")
                    if animated_splash:
                        assert enter.evaluate("""button => {
                            const dialog = button.closest("dialog");
                            button.click();
                            return dialog.open && dialog.getAnimations().some(animation =>
                                animation.effect.getKeyframes().at(-1).opacity === "0"
                            );
                        }""")
                    else:
                        enter.click()
                    expect(splash).to_be_hidden()
                    page.emulate_media(reduced_motion="reduce")
                    map_view = page.get_by_role("region", name="Saving Board", exact=True)
                    expect(map_view.locator(".map-place")).to_have_count(12)
                    expect(map_view.locator(".map-stop")).to_have_count(5)
                    expect(map_view).to_have_attribute("data-expanded", "true")
                    summary = page.get_by_role("region", name="Savings Summary", exact=True)
                    expect(summary).to_be_hidden()
                    assert map_view.locator(".meadow").bounding_box() == dict(x=0, y=0, **viewport)
                    inspector = map_view.get_by_role("complementary", name="Run Details")
                    expect(inspector).to_be_hidden()
                    first_stop = map_view.locator(".map-stop").first
                    if not automatic:
                        page.emulate_media(reduced_motion="no-preference")
                        expect(map_view.locator(".explorer-speech")).to_have_attribute("data-reduced", "false")
                        # Check rendered motion in both the WebGL and flat-map scenarios.
                        page.wait_for_function("""() => {
                            const bubble = document.querySelector('.explorer-speech');
                            const sprite = document.querySelector('.meadow .explorer');
                            const position = bubble.dataset.scene === 'true'
                                ? parseFloat(bubble.style.getPropertyValue('--head-y'))
                                : sprite?.getBoundingClientRect().y;
                            if (!Number.isFinite(position)) return false;
                            window.initialExplorerY ??= position;
                            return Math.abs(position - window.initialExplorerY) > 0.04;
                        }""")
                    first_stop.click()
                    if not automatic:
                        expect(first_stop).to_have_attribute("data-walking", "true")
                        expect(inspector).to_be_hidden()
                    expect(inspector).to_be_visible()
                    inspector.get_by_role("button", name="Close Details").click()
                    expect(inspector).to_be_hidden()
                    expect(first_stop).to_be_focused()
                    if not automatic:
                        next_stop = map_view.get_by_role("button", name=re.compile("OpenAI"))
                        next_stop.click()
                        expect(next_stop).to_have_attribute("data-walking", "true")
                        place = map_view.get_by_role("button", name="Training Center", exact=True)
                        place.click()
                        expect(place).to_have_attribute("data-walking", "true")
                        preview = page.get_by_role("dialog", name="Training Center")
                        expect(preview).to_be_visible()
                        expect(inspector).to_be_hidden()
                        preview.get_by_role("button", name="Close", exact=True).click()
                        expect(place).to_be_focused()
                        page.emulate_media(reduced_motion="reduce")
                    map_view.get_by_role("button", name="Exit Full Screen").click()
                    map_view.get_by_role("button", name="Full Screen", exact=True).click()
                    expect(map_view).to_have_attribute("data-expanded", "true")
                    map_view.get_by_role("button", name="Exit Full Screen").click()
                    expect(map_view).to_have_attribute("data-expanded", "false")
                    expect(summary.locator(".metric")).to_have_count(3)
                    expect(summary).to_be_visible()
                    assert summary.bounding_box()["y"] + summary.bounding_box()["height"] <= map_view.bounding_box()["y"]
                    approve = page.get_by_role("button", name="Approve Cancellation", exact=True)
                    expect(approve).to_be_enabled(timeout=30000)
                    check_design_labels(page)
                    if not false_success and not automatic:
                        check_collapsible_sidebar(page)
                        exercise_live_trail(page, env["RECOUP_DB_PATH"])
                    if false_success:
                        expect(page.locator(".meadow .explorer")).to_be_visible()
                        check_mobile_layout(page)
                    page.get_by_role("button", name="Message Recoup", exact=True).click()
                    chat = page.get_by_role("dialog")
                    if false_success:
                        assert chat.bounding_box()["width"] == viewport["width"]
                        assert chat.get_by_role("textbox", name="Message", exact=True).bounding_box()["height"] >= 44
                    for question, answer in [("What are my transactions?", "Demo Internet · $89.99"),
                                             ("Save me money", "$240.00 a year")]:
                        chat.get_by_role("textbox", name="Message", exact=True).fill(question)
                        chat.get_by_role("button", name="Send Message").click()
                        expect(chat.get_by_role("log")).to_contain_text(answer)
                    chat.get_by_role("button", name="Follow Live Run").click()
                    activity = page.get_by_role("region", name="Live Savings Run")
                    expect(activity).to_contain_text("$240.00")
                    page.locator(".meadow").get_by_role("button", name=re.compile("smol Machines")).click()
                    expect(activity.locator(".run-evidence")).to_contain_text("recurring payments")
                    expect(activity.locator(".run-next-check")).to_contain_text("compare the recurring-payment list")
                    page.locator(".meadow").get_by_role("button", name=re.compile("Notte")).click()
                    expect(activity.locator(".run-evidence")).to_contain_text("including taxes and fees")
                    expect(activity.locator(".run-next-check")).to_contain_text("published offer")
                    expect(activity.locator(".run-metrics")).to_contain_text("Run Time")
                    page.locator(".meadow").get_by_role("button", name=re.compile("Photon")).click()
                    expect(activity.locator(".run-evidence")).to_contain_text("dashboard chat")
                    assert page.locator(".brand img").evaluate("img => img.complete && img.naturalWidth > 0")
                    assert page.evaluate("""async () => {
                        await document.fonts.ready;
                        return getComputedStyle(document.querySelector('h1')).fontFamily.includes('Roboto Variable')
                            && [...document.fonts].some(f => f.family.includes('Roboto Variable') && f.status === 'loaded');
                    }""")
                    board = page.get_by_role("region", name="Saving Board", exact=True)
                    expect(board.locator("canvas")).to_have_count(1)
                    expect(page.locator("canvas")).to_have_count(1)
                    expect(board.locator(".board-flow")).to_contain_text("Savings Found")
                    bubble = board.locator(".explorer-speech span")
                    expect(bubble).to_contain_text("could save you")
                    expect(bubble).to_be_visible()
                    assert bubble.evaluate("""node => {
                        const box = node.getBoundingClientRect();
                        const map = node.closest('.meadow').getBoundingClientRect();
                        return box.left >= map.left && box.right <= map.right
                            && box.top >= map.top && box.bottom <= map.bottom;
                    }""")
                    if not false_success and not automatic:
                        expect(board.locator(".board-flow")).to_contain_text("Ready For Your Next Request", timeout=12000)
                        expect(board.get_by_role("button", name="Your Home", exact=True)).to_have_attribute("aria-current", "location")
                        board.get_by_role("button", name="Opportunity Hub", exact=True).click()
                        expect(activity.locator(".run-evidence")).to_contain_text("$240.00")
                    navigate_view(page, "Transactions")
                    expect(page.get_by_role("link", name="Xfinity").first).to_have_attribute("href", "https://www.xfinity.com/")
                    navigate_view(page, "Saving Board")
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
                        exercise_clear_chat(page, base)
                        page.get_by_role("button", name="Exit Full Screen").click()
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
                    location = "Gym" if false_success else "Your Vault"
                    expect(page.get_by_role("region", name="Saving Board").get_by_role("button", name=location, exact=True)).to_have_attribute("aria-current", "location")
                    inventory = page.get_by_role("region", name="Explorer Inventory")
                    expect(inventory).to_contain_text("Demo Fitness")
                    expect(inventory).to_contain_text("In Hand" if false_success else "In Sash")
                    expect(map_view.get_by_role("button", name="Gym", exact=True)).to_have_attribute(
                        "data-piece", "carrying" if false_success else "pocketed")
                    viewer = page.get_by_role("region", name="Merchant Browser")
                    expect(viewer).to_contain_text("Session ended")
                    viewer.get_by_role("button", name="Cancellation Review").click()
                    expect(viewer.locator("img")).to_have_attribute("alt", re.compile("cancellation review page"))
                    page.wait_for_function("document.querySelector('.merchant-view img')?.naturalWidth > 0")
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
                    savings_reply = page.get_by_role("log").get_by_text(
                        re.compile(r"cash recovered", re.IGNORECASE)
                    )
                    expect(savings_reply).to_contain_text(f"${annual / 100:.2f}")
                    expect(savings_reply).to_contain_text("$0.00")
                    if not false_success:
                        page.get_by_role("textbox", name="Message", exact=True).fill("Which card should I use for a $1,499 laptop?")
                        page.get_by_role("button", name="Send Message").click()
                        expect(page.get_by_role("log")).to_contain_text("$52.46")
                        page.get_by_role("button", name="Close", exact=True).click()
                        navigate_view(page, "My Cards")
                        page.get_by_label("Purchase Amount (USD)", exact=True).fill("1499")
                        page.get_by_role("combobox", name="Purchase Category").select_option("electronics")
                        page.get_by_role("button", name="Compare Cards", exact=True).click()
                        expect(page.get_by_test_id("reward-ranking")).to_contain_text("$74.95")
                        expect(page.get_by_test_id("incremental-reward")).to_contain_text("$52.46")
                        expect(page.get_by_role("button", name="Compare Cards", exact=True)).to_be_enabled()
                        check_design_labels(page)
                        assert len(get(base + "/api/rewards/history")) == 2
                        totals = get(base + "/api/dashboard")
                        assert totals["potential_rewards_cents"] == 7495
                        assert totals["estimated_annual_savings_cents"] == annual
                        assert totals["verified_recovery_cents"] == totals["rewards_earned_cents"] == 0
                        print("PASS  My Cards and chat compared the same wallet. Estimated $74.95, additional $52.46, earned $0.")
                    if false_success:
                        page.get_by_role("button", name="Close", exact=True).click()
                        navigate_view(page, "My Cards")
                    page.get_by_label("Purchase Amount (USD)", exact=True).fill("100")
                    page.get_by_role("combobox", name="Purchase Category").select_option("groceries")
                    page.get_by_role("button", name="Compare Cards", exact=True).click()
                    ranking = page.get_by_test_id("reward-ranking")
                    expect(ranking.get_by_role("heading", name="Card B")).to_be_visible()
                    expect(ranking).to_contain_text("$3.50")
                    ranking.locator("summary").first.click()
                    expect(ranking.get_by_text("5% on $100.00 in groceries.")).to_be_visible()
                    expect(page.get_by_label("Cash Back Rates For Card B")).to_contain_text("Groceries")
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    navigate_view(page, "Inbox")
                    approve_mail = page.get_by_role("button", name="Approve And Send Request", exact=True)
                    expect(approve_mail).to_be_enabled()
                    assert len(get(base + "/api/mail")["messages"]) == 1
                    approve_mail.click()
                    expect(page.get_by_text("Price Adjustment Update", exact=True)).to_be_visible(timeout=15000)
                    check_design_labels(page)
                    mail = get(base + "/api/mail")
                    assert mail["refund"]["status"] == "merchant_promised"
                    assert [m["direction"] for m in mail["messages"]] == ["inbound", "outbound", "inbound"]
                    assert get(base + "/api/dashboard")["verified_recovery_cents"] == 0
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    print("PASS  Local inbox retained receipt, approved request and merchant reply. Recovered cash $0.")
                    navigate_view(page, "Transactions")
                    table = page.get_by_role("table")
                    expect(table.get_by_role("row").filter(has_text="Demo Internet")).to_have_count(3)
                    expect(table.get_by_role("row").filter(has_text="Demo Electronics")).to_contain_text("$1,499.00")
                    check_design_labels(page)
                    for view in ("Agent Missions", "Your Vault"):
                        navigate_view(page, view)
                        expect(page.get_by_role("heading", level=1)).to_have_text(view)
                        check_design_labels(page)
                    if not false_success:
                        navigate_view(page, "Saving Board")
                        exercise_board_inbox(page, env["RECOUP_DB_PATH"])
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
