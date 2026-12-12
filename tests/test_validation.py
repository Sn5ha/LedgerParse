"""Tests for the rule-based validator and the Pydantic schema."""
import json
import os

import pytest

from validation.validator import validate_invoice

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "samples")


def good():
    """A fully correct invoice (10% tax on 55.00)."""
    return {
        "vendor": "ABC Supplies", "invoice_number": "INV-1", "invoice_date": "2026-11-18",
        "due_date": "2026-12-18", "currency": "INR",
        "line_items": [{"description": "Widgets", "quantity": 4, "unit_price": 10.0, "amount": 40.0},
                       {"description": "Cables", "quantity": 2, "unit_price": 7.5, "amount": 15.0}],
        "subtotal": 55.0, "tax": 5.5, "tax_rate": 10, "total": 60.5,
    }


def status_of(report, name_prefix):
    return [c["status"] for c in report["checks"] if c["check"].startswith(name_prefix)]


def test_correct_invoice_is_valid():
    r = validate_invoice(good())
    assert r["overall"] == "Valid"
    assert all(c["status"] == "Valid" for c in r["checks"])


def test_line_item_mismatch_is_error_with_expected_and_difference():
    inv = good(); inv["line_items"][0]["amount"] = 45.0
    r = validate_invoice(inv)
    check = next(c for c in r["checks"] if c["check"].startswith("Line 1"))
    assert check["status"] == "Error"
    assert (check["expected"], check["actual"], check["difference"]) == (40.0, 45.0, 5.0)


def test_subtotal_mismatch():
    inv = good(); inv["subtotal"] = 60.0
    assert status_of(validate_invoice(inv), "Subtotal") == ["Error"]


def test_tax_mismatch_when_rate_is_known():
    inv = good(); inv["tax"] = 9.0
    assert status_of(validate_invoice(inv), "Tax") == ["Error"]


def test_tax_not_checked_without_rate_and_not_marked_wrong():
    inv = good(); del inv["tax_rate"]
    r = validate_invoice(inv)
    assert status_of(r, "Tax") == []
    assert any("Tax" in s for s in r["skipped"])
    assert r["overall"] == "Valid"


def test_total_mismatch_is_error():
    inv = good(); inv["total"] = 70.0
    assert status_of(validate_invoice(inv), "Total") == ["Error"]


def test_total_mismatch_without_tax_is_only_a_warning():
    inv = good(); inv["tax"] = None; inv["tax_rate"] = None
    assert status_of(validate_invoice(inv), "Total") == ["Warning"]


def test_rounding_difference_is_accepted():
    inv = good(); inv["total"] = 60.51
    assert status_of(validate_invoice(inv), "Total") == ["Valid"]


def test_discount_and_shipping_are_accounted_for():
    inv = good(); inv["discount"] = 5.0; inv["shipping"] = 10.0
    inv["tax"] = 5.0; inv["total"] = 65.0  # 55 - 5 + 5 + 10 ; tax = 10% of (55-5)
    r = validate_invoice(inv)
    assert status_of(r, "Total") == ["Valid"] and status_of(r, "Tax") == ["Valid"]


def test_missing_important_fields_are_reported():
    inv = good(); inv["invoice_number"] = None; inv["total"] = None
    r = validate_invoice(inv)
    assert status_of(r, "Missing field: invoice_number") == ["Warning"]
    assert status_of(r, "Missing field: total") == ["Error"]
    assert r["overall"] == "Error"


def test_optional_due_date_is_not_required():
    inv = good(); inv["due_date"] = None
    assert validate_invoice(inv)["overall"] == "Valid"


@pytest.mark.parametrize("bad", ["2026-02-31", "31/02/2026", "not a date", "2026-13-01"])
def test_invalid_dates_are_errors(bad):
    inv = good(); inv["invoice_date"] = bad
    r = validate_invoice(inv)
    assert status_of(r, "Date: invoice_date") == ["Error"]
    assert status_of(r, "Total") == ["Valid"]  # other checks still run
    assert status_of(r, "Missing field: invoice_date") == []  # not reported twice


def test_due_date_before_invoice_date_warns():
    inv = good(); inv["due_date"] = "2026-11-01"
    assert status_of(validate_invoice(inv), "Due date") == ["Warning"]


def test_negative_values_warn():
    inv = good(); inv["line_items"][0]["quantity"] = -4; inv["line_items"][0]["amount"] = -40.0
    r = validate_invoice(inv)
    assert status_of(r, "Negative values") == ["Warning"]


def test_not_enough_data_is_skipped_not_wrong():
    inv = good(); inv["line_items"][0]["unit_price"] = None
    r = validate_invoice(inv)
    assert not any(c["check"].startswith("Line 1") for c in r["checks"])
    assert any("Line 1" in s for s in r["skipped"])
    assert r["overall"] == "Valid"


def test_bad_number_gives_meaningful_schema_error():
    inv = good(); inv["total"] = "abc"
    r = validate_invoice(inv)
    assert r["overall"] == "Error"
    assert any(c["check"] == "Format: total" for c in r["checks"])


def test_bad_currency_is_a_schema_error():
    inv = good(); inv["currency"] = "rupees"
    assert any(c["check"] == "Format: currency" for c in validate_invoice(inv)["checks"])


def test_numbers_with_commas_and_symbols_are_accepted():
    inv = good(); inv["total"] = "Rs. 60.50"; inv["subtotal"] = "55.00"
    assert validate_invoice(inv)["overall"] == "Valid"


def test_empty_strings_from_the_form_become_missing_values():
    inv = good(); inv["vendor"] = ""; inv["due_date"] = ""; inv["tax"] = ""
    r = validate_invoice(inv)
    assert status_of(r, "Missing field: vendor") == ["Warning"]


# ----- the 15 samples: validator vs the recorded expectation ---------------
def test_validator_matches_recorded_expectations_for_all_samples():
    with open(os.path.join(SAMPLES, "expected_validation.json")) as f:
        expectations = json.load(f)
    assert len(expectations) == 15
    for name, exp in expectations.items():
        with open(os.path.join(SAMPLES, "expected_json", name + ".json"), encoding="utf-8") as f:
            report = validate_invoice(json.load(f))
        assert report["overall"] == exp["overall"], name
        failing = [c["check"] for c in report["checks"] if c["status"] != "Valid"]
        for wanted in exp["failing_checks"]:
            assert any(c.startswith(wanted) for c in failing), (name, wanted, failing)
        if not exp["failing_checks"]:
            assert failing == [], (name, failing)
