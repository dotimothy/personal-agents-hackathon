import json
import os

from playwright.sync_api import sync_playwright, expect

from backend import deal_scan, gym_browser


def test_notte_merchant_pages(portal):
    with portal(), sync_playwright() as driver, driver.chromium.launch() as browser:
        base = "http://127.0.0.1:" + os.environ["RECOUP_MERCHANT_PORT"]
        page = browser.new_page(viewport={"width":390, "height":844}, java_script_enabled=False)
        page.goto(base+"/trials/trial_audio")
        expect(page.get_by_role("heading",name="Your Subscription")).to_be_visible()
        page.get_by_role("link",name="Manage Renewal").click()
        page.get_by_text("Renewal Terms",exact=True).click()
        expect(page.locator("details p")).to_contain_text("$8.99 per month")
        page.get_by_role("link",name="Keep Trial").click()
        expect(page.locator("#trial")).to_have_attribute("data-status","active")
        page.get_by_role("link",name="Manage Renewal").click()
        page.get_by_role("button",name="Cancel Free Trial").click()
        expect(page.get_by_role("heading",name="Cancellation Receipt")).to_be_visible()
        expect(page.get_by_text("DEMO-TRIAL_AUDIO")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.goto(base+"/offers/internet")
        markdown = "\n".join("| "+" | ".join(row.locator("th,td").all_text_contents())+" |"
                             for row in page.locator("tbody tr").all())
        offer = json.loads(deal_scan.FIXTURE.read_text())["internet"]["offer"]
        assert gym_browser.parse_offer(markdown) == offer
        assert gym_browser.parse_offer(markdown.replace("_", r"\_")) == offer
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_every_transaction_has_its_own_receipt(portal):
    import csv
    from urllib.error import HTTPError
    from urllib.request import urlopen
    import pytest
    from backend.discovery import FIXTURE
    from mock_merchants.portal import money, day

    with portal(), FIXTURE.open(newline="") as fixture:
        base = "http://127.0.0.1:" + os.environ["RECOUP_MERCHANT_PORT"] + "/transactions/"
        for charge in csv.DictReader(fixture):
            with urlopen(base + charge["source_id"]) as response:
                html = response.read().decode()
            assert charge["merchant"] in html
            assert day(charge["posted_on"]) in html
            assert money(int(charge["amount_cents"])) in html
            assert "Back To Transactions" in html
        with pytest.raises(HTTPError) as exc:
            urlopen(base + "missing")
        assert exc.value.code == 404
