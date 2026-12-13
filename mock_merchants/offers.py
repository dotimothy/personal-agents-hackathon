"""Public residential offer sheet. Only offer terms are published."""
from html import escape

from mock_merchants import portal


def sheet(offer):
    price = portal.money(offer["base_monthly_cents"] + offer["monthly_fees_cents"] + offer["monthly_taxes_cents"])
    rows = [
        ("Service",offer["service"]), ("Download Speed",f'{offer["download_mbps"]} Mbps'),
        ("Upload Speed",f'{offer["upload_mbps"]} Mbps'), ("Data Allowance",offer["data_allowance"].title()),
        ("Base Monthly Price",portal.money(offer["base_monthly_cents"])),
        ("Monthly Fees",portal.money(offer["monthly_fees_cents"])), ("Monthly Taxes",portal.money(offer["monthly_taxes_cents"])),
        ("Setup Fee",portal.money(offer["setup_fee_cents"])), ("Early Exit Fee",portal.money(offer["exit_fee_cents"])),
        ("Contract Length",f'{offer["contract_months"]} months'), ("Currency",offer["currency"]),
        ("Available From",offer["effective_on"]), ("Price Guaranteed Through",offer["price_guaranteed_through"]),
        ("Existing Customer Eligibility","Yes" if offer["eligible_for_existing_account"] else "No"),
        ("Service Area",offer["address_id"]), ("Offer Reference",offer["source_id"]),
    ]
    table = ('<table class="facts"><caption>Broadband Plan Details</caption><tbody>' +
             ''.join(f'<tr><th scope="row">{key}</th><td>{escape(value)}</td></tr>' for key,value in rows) +
             '</tbody></table>')
    return portal.render("fiber", f'Residential Fiber {offer["download_mbps"]}',
                         "Review residential internet pricing, connection speeds and eligibility.",
                         "Residential Fiber", "Monthly Total", price, "Includes monthly fees and taxes.",
                         "Plan Fact Sheet", "Published Offer", table)
