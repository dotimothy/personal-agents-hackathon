"""Read and operate the controlled Demo Fitness portal through Chromium."""

import os
from contextlib import ExitStack, contextmanager
from typing import TypedDict
from urllib.parse import urlsplit

from backend import browser_activity
from playwright.sync_api import Page, sync_playwright


class Membership(TypedDict):
    status: str
    monthly_price_cents: int
    fee_cents: int
    effective_date: str
    confirmation_reference: str | None


class TermsChanged(RuntimeError):
    """The reviewed terms differ from the user's approved scope."""


@contextmanager
def merchant_page(entry="/gym"):
    port = int(os.getenv("RECOUP_MERCHANT_PORT", "8001"))
    if not 1 <= port <= 65535:
        raise ValueError("Invalid local gym portal port")
    origin = f"http://127.0.0.1:{port}"
    channel = os.getenv("RECOUP_CHROME_CHANNEL") or None
    with sync_playwright() as engine:
        browser = engine.chromium.launch(channel=channel)
        try:
            context = browser.new_context(service_workers="block", java_script_enabled=False)
            def local_only(route):
                parsed = urlsplit(route.request.url)
                if parsed.scheme == "http" and parsed.netloc == f"127.0.0.1:{port}":
                    route.continue_()
                else:
                    route.abort()
            context.route("**/*", local_only)
            page = context.new_page()
            page.set_default_timeout(5000)
            response = page.goto(origin + entry)
            if not response or not response.ok:
                raise RuntimeError("The simulated gym account is unavailable")
            yield page
        finally:
            browser.close()


def observed(page: Page) -> Membership:
    def value(field: str) -> str:
        result = page.locator(f"#{field}").get_attribute("data-value")
        if result is None:
            raise ValueError(f"Missing merchant field {field}")
        return result

    status = value("status")
    if status not in {"active", "cancelled"}:
        raise ValueError("Unrecognized merchant membership state")
    return Membership(
        status=status,
        monthly_price_cents=int(value("monthly_price_cents")),
        fee_cents=int(value("fee_cents")),
        effective_date=value("effective_date"),
        confirmation_reference=value("confirmation_reference") or None,
    )


def read_membership() -> Membership:
    with merchant_page() as page:
        return observed(page)


@contextmanager
def action_page(entry, *, record=True):
    from backend.integrations import notte_browser
    from backend.integrations.credentials import provider_key

    with ExitStack() as stack:
        page = None
        provider = "Local Chromium"
        if os.getenv("RECOUP_PROVIDERS") == "1" and (key := provider_key("notte")):
            try:
                page = stack.enter_context(notte_browser.page(key, int(os.getenv("RECOUP_MERCHANT_PORT", "8001")), entry))
                provider = "Notte"
            except Exception:
                # Only session setup can fall back. Never replay a merchant submission.
                provider = "Local Chromium (Notte Unavailable)"
        if page is None:
            page = stack.enter_context(merchant_page(entry))
        if record:
            stack.enter_context(browser_activity.watch(page, provider))
        yield page, provider


def cancel_membership(*, expected_terms: dict | None = None, on_page=None) -> Membership:
    approved = expected_terms if expected_terms is not None else {
        "fee_cents": 0, "monthly_price_cents": 5000, "effective_date": "2027-01-01",
    }
    with action_page("/gym", record=on_page is not None) as (page, provider):
        if on_page:
            on_page(provider, "Membership", page)
        account = observed(page)
        if account["status"] == "cancelled":
            return account
        page.locator('a[href="/gym/review"]').click()
        if on_page:
            on_page(provider, "Cancellation Review", page)
        review = observed(page)
        material = ("fee_cents", "monthly_price_cents", "effective_date")
        if review["fee_cents"] != 0 or any(review[key] != approved.get(key) for key in material):
            raise TermsChanged("The final cancellation terms differ from the approval")
        browser_activity.action(provider, "Check Cancellation Terms", "Reviewed the price, effective date and zero fee at /gym/review")
        with page.expect_response(lambda response: response.url.endswith("/gym/cancel")) as submission:
            page.locator('form[action="/gym/cancel"] button[type="submit"]').click()
        browser_activity.action(provider, "Submit Cancellation", f"Clicked the cancellation button · POST /gym/cancel · HTTP {submission.value.status}")
        if submission.value.status == 409:
            raise TermsChanged("The merchant terms changed during submission")
        if not submission.value.ok:
            raise RuntimeError("The local merchant could not confirm submission")
        # This observes the confirmation screen. The mission worker separately
        # calls read_membership() before recording a verified cancellation.
        if on_page:
            on_page(provider, "Merchant Response", page)
        return observed(page)


def parse_offer(markdown):
    """Read either the legacy JSON catalog or the merchant's visible broadband fact sheet."""
    import json
    import re
    from decimal import Decimal

    text = markdown.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.split("\n", 1)[1][:-3].strip()
    if text.startswith("{"):
        return json.loads(text)
    rows = {}
    for line in text.splitlines():
        cells = [cell.strip().strip("*").strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 2:
            rows[cells[0]] = cells[1].replace(r"\_", "_")
    def cents(label):
        value = rows[label]
        if not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", value):
            raise ValueError("Invalid rate on the offer sheet")
        return int(Decimal(value[1:]) * 100)
    return dict(source_id=rows["Offer Reference"], service=rows["Service"], address_id=rows["Service Area"],
                download_mbps=int(rows["Download Speed"].removesuffix(" Mbps")),
                upload_mbps=int(rows["Upload Speed"].removesuffix(" Mbps")), data_allowance=rows["Data Allowance"].lower(),
                contract_months=int(rows["Contract Length"].removesuffix(" months")), currency=rows["Currency"],
                effective_on=rows["Available From"], price_guaranteed_through=rows["Price Guaranteed Through"],
                eligible_for_existing_account=rows["Existing Customer Eligibility"] == "Yes",
                base_monthly_cents=cents("Base Monthly Price"), monthly_fees_cents=cents("Monthly Fees"),
                monthly_taxes_cents=cents("Monthly Taxes"), setup_fee_cents=cents("Setup Fee"), exit_fee_cents=cents("Early Exit Fee"))


def read_catalog_offer():
    """Scrape only the configured public demo offer page through Notte."""
    import json
    from urllib.request import Request, urlopen

    url = os.getenv("RECOUP_OFFER_URL", "")
    from backend.integrations.credentials import provider_key

    if os.getenv("RECOUP_PROVIDERS") != "1" or not url:
        return None, "Local offer catalog"
    try:
        key = provider_key("notte")
        if not key:
            return None, "Notte unconfigured · local offer catalog"
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Expected a public HTTPS offer page")
        request = Request("https://api.notte.cc/scrape",
                          data=json.dumps({"url": url, "scrape_links": False}).encode(),
                          headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        with urlopen(request, timeout=15) as response:
            markdown = json.loads(response.read(131072))["markdown"].strip()
        offer = parse_offer(markdown)
        if not isinstance(offer, dict) or not offer.get("source_id"):
            raise ValueError("Unrecognized catalog record")
        return offer, "Read public offer with Notte"
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None, "Notte unavailable · local offer catalog"

def order_query(order):
    from urllib.parse import urlencode
    return urlencode({key: order[key] for key in ("order", "address", "date", "services", "action")})


def schedule_move(order, on_page):
    with action_page("/move/review?" + order_query(order)) as (page, provider):
        stage = "Cancellation" if order["action"] == "end" else "Enrollment"
        on_page(provider, stage + " Review", page)
        if page.locator("#order-state").get_attribute("data-order") != order["order"]:
            raise TermsChanged("Unexpected move order")
        for key in ("order", "address", "date", "services", "action"):
            if page.locator(f'form input[name="{key}"]').input_value() != order[key]:
                raise TermsChanged("Move terms changed")
        browser_activity.action(provider, "Check Order Terms", "Matched the service, address, action and effective date at /move/review")
        with page.expect_response(lambda r: r.url.endswith("/move/submit")) as response:
            page.get_by_role("button", name="Cancel Old Services" if order["action"] == "end" else "Enroll New Services").click()
        button = "Cancel Old Services" if order["action"] == "end" else "Enroll New Services"
        browser_activity.action(provider, "Submit Merchant Order", f"Clicked ‘{button}’ · POST /move/submit · HTTP {response.value.status}")
        if response.value.ok:
            on_page(provider, stage + " Receipt", page)


def verify_move(order):
    with merchant_page("/move/status?" + order_query(order)) as page:
        state = page.locator("#order-state")
        return state.get_attribute("data-state") == "Scheduled" and state.get_attribute("data-order") == order["order"]


def cancel_trial(trial):
    entry = "/trials/" + trial["source_id"]
    receipt = "/transactions/" + trial["source_id"] + "?agent=true"
    with action_page(receipt) as (page, provider):
        page.get_by_role("link", name="Open Subscription").click()
        page.get_by_role("link", name="Manage Renewal").click()
        page.get_by_text("Renewal Terms", exact=True).click()
        form = page.locator("#trial")
        expected = {"account":trial["source_id"], "merchant":trial["merchant"], "ends":trial["ends_on"],
                    "price":str(trial["monthly_cents"]), "fee":"0", "status":"active"}
        if any(form.get_attribute("data-"+key) != value for key,value in expected.items()):
            raise TermsChanged("The trial account or renewal terms changed.")
        button = page.get_by_role("button", name="Cancel Free Trial")
        button.focus()
        with page.expect_response(lambda response: response.url.endswith(entry + "/cancel")) as submission:
            button.click()
        if not submission.value.ok:
            raise TermsChanged("The merchant did not accept the trial cancellation.")
        page.locator('#trial[data-status="cancelled"]').wait_for()


def verified_trial(trial):
    with merchant_page("/trials/" + trial["source_id"]) as page:
        record = page.locator("#trial")
        expected = {"account":trial["source_id"], "merchant":trial["merchant"], "ends":trial["ends_on"],
                    "price":str(trial["monthly_cents"]), "fee":"0", "status":"cancelled"}
        if all(record.get_attribute("data-"+k) == v for k,v in expected.items()):
            return record.get_attribute("data-receipt")
        return None


def cancel_concert_ticket(paid_cents):
    with action_page("/ticket/order?agent=true") as (page, _provider):
        page.get_by_role("link", name="Review Ticket Cancellation").click()
        record = page.locator("#ticket-order")
        expected = {"source": "demo_john_summit", "price": str(paid_cents), "refund": str(paid_cents),
                    "fee": "0", "status": "valid"}
        if any(record.get_attribute("data-" + k) != v for k, v in expected.items()):
            raise TermsChanged("The ticket no longer qualifies for a full, fee-free refund.")
        with page.expect_response(lambda r: r.url.endswith("/ticket/cancel")) as response:
            page.get_by_role("button", name="Cancel Ticket").click()
        if not response.value.ok:
            raise TermsChanged("Ticket cancellation was not accepted.")


def verified_concert_ticket(paid_cents, *, posted=False):
    with merchant_page("/ticket/order") as page:
        record = page.locator("#ticket-order")
        expected = {"source": "demo_john_summit", "status": "cancelled", "fee": "0",
                    "price": str(paid_cents), "refund": str(paid_cents)}
        if posted:
            expected["credit-cents"] = str(paid_cents)
        if all(record.get_attribute("data-" + k) == v for k,v in expected.items()):
            return record.get_attribute("data-receipt") or None
        return None
