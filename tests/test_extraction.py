"""Tests for PDF extraction, OCR and regex field extraction."""
import os

import pytest
from PIL import Image

import evaluate
from extraction.data_extractor import extract_invoice_fields, parse_date
from extraction.ocr_extractor import extract_text_from_image
from extraction.pdf_extractor import extract_text_from_pdf

INV = os.path.join(os.path.dirname(__file__), "..", "samples", "invoices")


# ----- text extraction ------------------------------------------------------
def test_pdf_text_extraction_uses_pymupdf():
    text, method = extract_text_from_pdf(os.path.join(INV, "invoice_01.pdf"))
    assert method == "pdf_text"
    assert "INV-2041" in text and "ABC Supplies" in text


def test_table_row_stays_on_one_line():
    text, _ = extract_text_from_pdf(os.path.join(INV, "invoice_01.pdf"))
    assert any("Widgets" in l and "40.00" in l for l in text.splitlines())


def test_scanned_pdf_falls_back_to_ocr():
    text, method = extract_text_from_pdf(os.path.join(INV, "invoice_08.pdf"))
    assert method == "ocr"
    assert "Kestrel" in text


@pytest.mark.parametrize("name", ["invoice_05.png", "invoice_07.jpg"])
def test_image_ocr(name):
    text = extract_text_from_image(os.path.join(INV, name))
    assert "Total" in text or "Amount Due" in text


def test_blank_image_gives_no_text(tmp_path):
    path = tmp_path / "blank.png"
    Image.new("RGB", (800, 600), "white").save(path)
    assert extract_text_from_image(str(path)).strip() == ""


# ----- regex field extraction -----------------------------------------------
@pytest.mark.parametrize("line,expected", [
    ("Invoice No: INV-100", "INV-100"),
    ("Invoice Number: A-77/2026", "A-77/2026"),
    ("Bill No: 8841", "8841"),
    ("Invoice #: GH-88213", "GH-88213"),
    ("Invoice: NCS-10492", "NCS-10492"),
])
def test_invoice_number_label_variants(line, expected):
    inv, _ = extract_invoice_fields("Some Vendor\n" + line)
    assert inv["invoice_number"] == expected


@pytest.mark.parametrize("token,iso", [
    ("2026-11-18", "2026-11-18"), ("18/11/2026", "2026-11-18"), ("18-11-2026", "2026-11-18"),
    ("18 Nov 2026", "2026-11-18"), ("Nov 18, 2026", "2026-11-18"), ("18 November 2026", "2026-11-18"),
])
def test_date_formats(token, iso):
    assert parse_date(token) == iso


def test_invalid_date_is_kept_as_raw_text_and_flagged():
    inv, review = extract_invoice_fields("Vendor X\nInvoice No: A-1\nDate: 31/02/2026")
    assert inv["invoice_date"] == "31/02/2026"
    assert "invoice_date" in review


def test_due_date_is_separate_from_invoice_date():
    inv, _ = extract_invoice_fields("V Ltd\nDate: 01/12/2026\nDue Date: 16/12/2026")
    assert (inv["invoice_date"], inv["due_date"]) == ("2026-12-01", "2026-12-16")


@pytest.mark.parametrize("label", ["Tax", "GST", "VAT", "Sales Tax"])
def test_tax_label_variants(label):
    inv, _ = extract_invoice_fields(f"V Ltd\nSubtotal 100.00\n{label} 10.00\nTotal 110.00")
    assert inv["tax"] == 10.0


def test_tax_rate_and_split_taxes():
    inv, _ = extract_invoice_fields("V\nSubtotal 100.00\nCGST (9%) 9.00\nSGST (9%) 9.00\nTotal 118.00")
    assert inv["tax"] == 18.0 and inv["tax_rate"] == 18.0


@pytest.mark.parametrize("label", ["Total", "Grand Total", "Amount Due", "Balance Due", "TOTAL"])
def test_total_label_variants(label):
    inv, _ = extract_invoice_fields(f"V Ltd\nSubtotal 90.00\n{label} Rs. 99.50")
    assert inv["total"] == 99.5


def test_subtotal_is_not_mistaken_for_total():
    inv, _ = extract_invoice_fields("V\nSub Total 50.00")
    assert inv["subtotal"] == 50.0 and inv["total"] is None


def test_currency_detection():
    assert extract_invoice_fields("V\nTotal Rs. 5.00")[0]["currency"] == "INR"
    assert extract_invoice_fields("V\nTotal $5.00")[0]["currency"] == "USD"
    assert extract_invoice_fields("V\nTotal £5.00")[0]["currency"] == "GBP"
    assert extract_invoice_fields("V\nTotal EUR 5.00")[0]["currency"] == "EUR"


def test_line_item_layouts():
    text = "V\nWidgets 4 10.00 40.00\n2 Cables 7.50 15.00\n1. Pens 3 x 2.00 6.00\nNotes 2 20.00\nTotal 81.00"
    items = extract_invoice_fields(text)[0]["line_items"]
    assert [(i["description"], i["quantity"], i["unit_price"], i["amount"]) for i in items] == [
        ("Widgets", 4, 10.0, 40.0), ("Cables", 2, 7.5, 15.0), ("Pens", 3, 2.0, 6.0), ("Notes", 2, None, 20.0)]


def test_discount_and_shipping_extracted_as_positive_numbers():
    inv, _ = extract_invoice_fields("V\nSubtotal 100.00\nDiscount (10%) -10.00\nShipping 5.00\nTotal 95.00")
    assert inv["discount"] == 10.0 and inv["shipping"] == 5.0


def test_missing_fields_are_null_not_invented():
    inv, review = extract_invoice_fields("just some words with no invoice data at all")
    for key in ("invoice_number", "invoice_date", "due_date", "currency", "subtotal", "tax", "total"):
        assert inv[key] is None
    assert inv["line_items"] == []
    assert "total" in review and "line_items" in review


# ----- whole sample dataset -------------------------------------------------
@pytest.fixture(scope="module")
def results():
    return evaluate.run_all()


def test_there_are_exactly_15_samples_with_expected_json(results):
    assert len(results) == 15
    for name in results:
        assert os.path.exists(os.path.join(evaluate.SAMPLES, "expected_json", name + ".json"))


def test_digital_pdfs_are_extracted_perfectly(results):
    """Text-layer PDFs involve no OCR noise, so every field must match."""
    digital = {n: r for n, r in results.items() if r["method"] == "pdf_text"}
    assert len(digital) == 8
    counts, wrong = evaluate.score(digital)
    assert all(not w for w in wrong.values()), wrong
    assert all(ok == total for ok, total in counts.values())


def test_ocr_samples_reach_a_minimum_accuracy(results):
    """A regression floor (not a claim of perfection): OCR is allowed a few misreads."""
    ocr = {n: r for n, r in results.items() if r["method"] == "ocr"}
    counts, _ = evaluate.score(ocr)
    ok = sum(c[0] for c in counts.values()); total = sum(c[1] for c in counts.values())
    assert ok / total >= 0.90
