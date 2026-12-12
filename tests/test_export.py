"""Tests for CSV export."""
import csv
import io

import pytest

from export.csv_exporter import COLUMNS, invoice_to_csv, safe_text
from validation.schemas import Invoice


def make(**over):
    data = {"vendor": "ABC", "invoice_number": "INV-1", "invoice_date": "2026-11-18", "currency": "INR",
            "line_items": [{"description": "Widgets", "quantity": 4, "unit_price": 10, "amount": 40},
                           {"description": "Cables", "quantity": 2, "unit_price": 7.5, "amount": 15}],
            "subtotal": 55, "tax": 5.5, "total": 60.5}
    data.update(over)
    return Invoice.model_validate(data)


def rows_of(text):
    return list(csv.DictReader(io.StringIO(text)))


def test_header_and_one_row_per_line_item():
    text = invoice_to_csv(make(), "Valid")
    assert text.splitlines()[0].split(",") == COLUMNS
    rows = rows_of(text)
    assert len(rows) == 2
    assert rows[0]["vendor"] == rows[1]["vendor"] == "ABC"      # invoice fields repeated
    assert [r["item_description"] for r in rows] == ["Widgets", "Cables"]
    assert rows[1]["line_number"] == "2" and rows[0]["validation_status"] == "Valid"
    assert rows[0]["total"] == "60.5" and rows[0]["invoice_date"] == "2026-11-18"


def test_invoice_without_line_items_still_exports_one_row():
    rows = rows_of(invoice_to_csv(make(line_items=[]), "Warning"))
    assert len(rows) == 1 and rows[0]["item_description"] == ""


@pytest.mark.parametrize("text", ["\tTAB", "\rCR"])
def test_safe_text_handles_control_characters(text):
    assert safe_text(text).startswith("'")


@pytest.mark.parametrize("text", ["=1+1", "+SUM(A1)", "-2+3", "@cmd", "=HYPERLINK(\"http://x\")"])
def test_formula_injection_is_neutralised(text):
    assert safe_text(text).startswith("'")
    rows = rows_of(invoice_to_csv(make(vendor=text, line_items=[{"description": text}]), "Valid"))
    assert rows[0]["vendor"].startswith("'") and rows[0]["item_description"].startswith("'")


def test_normal_text_is_unchanged():
    assert safe_text("Normal Vendor - Ltd") == "Normal Vendor - Ltd"
    assert safe_text(None) == ""


def test_commas_and_quotes_survive_round_trip():
    rows = rows_of(invoice_to_csv(make(vendor='Smith, "Jones" & Co'), "Valid"))
    assert rows[0]["vendor"] == 'Smith, "Jones" & Co'
