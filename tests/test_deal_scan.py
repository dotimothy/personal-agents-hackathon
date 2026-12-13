import json
import sqlite3
from datetime import timedelta

import pytest

from backend import deal_scan


@pytest.fixture
def fixture():
    return json.loads(deal_scan.FIXTURE.read_text())


@pytest.mark.parametrize(("section", "field", "value"), [
    ("offer", "upload_mbps", 20), ("current", "download_mbps", None), ("offer", "data_allowance", None),
    ("offer", "currency", "CAD"), ("current", "currency", None), ("offer", "service", "Wireless"),
    ("offer", "monthly_fees_cents", None), ("current", "monthly_taxes_cents", False),
    ("offer", "contract_months", 12), ("offer", "address_id", "another home"),
    ("offer", "effective_on", "2027-01-01"), ("offer", "price_guaranteed_through", "2027-03-01"),
    ("offer", "eligible_for_existing_account", None), ("offer", "exit_fee_cents", 100),
    ("current", "exit_fee_cents", 24000), ("offer", "setup_fee_cents", -1),
])
def test_unproven_or_unprofitable_offer_excluded(fixture, section, field, value):
    record = fixture["internet"]
    record[section][field] = value
    assert deal_scan.internet_deals(record) == []


def test_net_savings_prices_include_known_fees_and_taxes(fixture):
    record = fixture["internet"]
    record["offer"]["setup_fee_cents"] = 2500
    record["current"]["exit_fee_cents"] = 1200
    record["offer"]["monthly_taxes_cents"] += 150
    record["offer"]["monthly_fees_cents"] += 50
    deal, = deal_scan.internet_deals(record)
    assert deal["current_monthly_cents"] == 8999
    assert deal["offer_monthly_cents"] == 7199
    assert deal["one_time_cost_cents"] == 3700
    assert deal["estimated_annual_savings_cents"] == 17900
    assert "month-to-month" in deal["evidence"]


@pytest.mark.parametrize(("field", "value"), [
    ("complete", False), ("complete", 1), ("coverage_start", "unknown"),
    ("coverage_end", "2026-12-10"), ("exported_on", "2026-12-10"),
    ("missing_days", ["2026-12-01"]), ("visits", None), ("visits", ["2026-12-20"]),
    ("visits", ["2026-12-12"]), ("merchant", "Different Gym"), ("account_id", "different_account"),
])
def test_unknown_stale_or_recent_attendance_cannot_qualify(fixture, field, value):
    record = fixture["attendance"]
    record[field] = value
    assert not deal_scan.gym_usage(record)["eligible"]


def test_complete_coverage_and_last_visit_threshold(fixture):
    record = fixture["attendance"]
    today = deal_scan.DEMO_DATE
    record["visits"] = [(today - timedelta(days=60)).isoformat()]
    assert deal_scan.gym_usage(record)["eligible"]
    record["visits"] = [(today - timedelta(days=59)).isoformat()]
    assert not deal_scan.gym_usage(record)["eligible"]
    record["visits"] = []
    record["coverage_start"] = (today - timedelta(days=58)).isoformat()
    assert not deal_scan.gym_usage(record)["eligible"]
    record["coverage_start"] = (today - timedelta(days=59)).isoformat()
    assert deal_scan.gym_usage(record)["eligible"]


def test_scoped_durable_deduplicated_discovery(tmp_path):
    path = tmp_path / "state.sqlite3"
    with sqlite3.connect(path) as db:
        before = deal_scan.latest(db, "demo_user")
        assert not before["deals"] and not before["usage"]["eligible"]
        found = deal_scan.scan(db, "demo_user")
        deal, = found["deals"]
        assert (deal["current_monthly_cents"], deal["offer_monthly_cents"], deal["estimated_annual_savings_cents"]) == (8999, 6999, 24000)
        assert found["usage"]["eligible"] and found["usage"]["unused_days"] == 76
        assert found["usage"]["as_of"] == "2026-12-13"
        writes = db.total_changes
        assert deal_scan.scan(db, "demo_user") == found
        assert db.total_changes == writes
        other = deal_scan.scan(db, "another_user")
        assert other["deals"] == [] and not other["usage"]["eligible"]
        assert [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")] == ["auto_discovery"]
    with sqlite3.connect(path) as db:
        assert deal_scan.latest(db, "demo_user") == found
        assert deal_scan.latest(db, "another_user") == other


def test_rescan_replaces_previously_eligible_findings(tmp_path, monkeypatch, fixture):
    path = tmp_path / "fixture.json"
    monkeypatch.setattr(deal_scan, "FIXTURE", path)
    path.write_text(json.dumps(fixture))
    with sqlite3.connect(":memory:") as db:
        assert deal_scan.scan(db, "demo_user")["usage"]["eligible"]
        del fixture["attendance"]
        del fixture["internet"]["offer"]["base_monthly_cents"]
        path.write_text(json.dumps(fixture))
        scan = deal_scan.scan(db, "demo_user")
        assert not scan["usage"]["eligible"] and scan["deals"] == []
        assert deal_scan.latest(db, "demo_user") == scan
        assert db.execute("SELECT COUNT(*) FROM auto_discovery").fetchone()[0] == 1
