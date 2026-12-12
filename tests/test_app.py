"""Tests for the Flask API: input validation, safe errors, temp-file cleanup."""
import glob
import io
import os
import tempfile

import pytest
from PIL import Image

import app as app_module

INV = os.path.join(os.path.dirname(__file__), "..", "samples", "invoices")
TEXT = "ABC Supplies\nInvoice No: INV-9\nDate: 2026-11-18\nWidgets 4 10.00 40.00\nSubtotal 40.00\nTotal 40.00"


@pytest.fixture()
def client():
    app_module.app.config["TESTING"] = False  # use the real error handlers
    return app_module.app.test_client()


def upload(client, name, data, ctype="application/octet-stream"):
    return client.post("/api/extract", data={"file": (io.BytesIO(data), name, ctype)},
                       content_type="multipart/form-data")


def test_index_page_and_security_headers(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "script-src 'self'" in r.headers["Content-Security-Policy"]


def test_paste_text_extracts_and_validates(client):
    r = client.post("/api/extract", data={"text": TEXT})
    body = r.get_json()
    assert r.status_code == 200
    assert body["invoice"]["invoice_number"] == "INV-9" and body["method"] == "pasted_text"
    assert body["validation"]["overall"] in ("Valid", "Warning", "Error")


def test_real_pdf_and_image_upload(client):
    for name, ctype in (("invoice_01.pdf", "application/pdf"), ("invoice_05.png", "image/png")):
        with open(os.path.join(INV, name), "rb") as f:
            r = upload(client, name, f.read(), ctype)
        assert r.status_code == 200 and r.get_json()["invoice"]["total"] is not None


def test_no_input_is_rejected(client):
    r = client.post("/api/extract", data={})
    assert r.status_code == 400 and "error" in r.get_json()


@pytest.mark.parametrize("name", ["malware.exe", "notes.txt", "noextension", "x.pdf.exe"])
def test_wrong_extension_rejected(client, name):
    assert upload(client, name, b"%PDF-1.4 fake").status_code == 400


def test_fake_pdf_with_wrong_content_rejected(client):
    r = upload(client, "fake.pdf", b"this is not a pdf at all")
    assert r.status_code == 400 and "does not match" in r.get_json()["error"]


def test_png_disguised_as_pdf_rejected(client):
    buf = io.BytesIO(); Image.new("RGB", (50, 50)).save(buf, "PNG")
    assert upload(client, "x.pdf", buf.getvalue()).status_code == 400


def test_too_large_file_rejected(client):
    old = app_module.app.config["MAX_CONTENT_LENGTH"]
    app_module.app.config["MAX_CONTENT_LENGTH"] = 1000
    try:
        r = upload(client, "big.pdf", b"%PDF" + b"0" * 5000)
        assert r.status_code == 413 and "too large" in r.get_json()["error"].lower()
    finally:
        app_module.app.config["MAX_CONTENT_LENGTH"] = old


def test_unreadable_image_gives_clear_message(client):
    buf = io.BytesIO(); Image.new("RGB", (800, 600), "white").save(buf, "PNG")
    r = upload(client, "blank.png", buf.getvalue(), "image/png")
    assert r.status_code == 400 and "No readable text" in r.get_json()["error"]


def test_corrupt_pdf_gives_safe_error_without_traceback(client):
    r = upload(client, "broken.pdf", b"%PDF-1.4 garbage garbage")
    assert r.status_code == 400
    assert "Traceback" not in r.get_data(as_text=True)


def test_temp_files_are_cleaned_up(client):
    before = set(glob.glob(os.path.join(tempfile.gettempdir(), "invoice_*")))
    with open(os.path.join(INV, "invoice_01.pdf"), "rb") as f:
        upload(client, "invoice_01.pdf", f.read(), "application/pdf")
    upload(client, "broken.pdf", b"%PDF-1.4 garbage")  # also on failure
    assert set(glob.glob(os.path.join(tempfile.gettempdir(), "invoice_*"))) == before


def test_pasted_text_too_long_rejected(client):
    assert client.post("/api/extract", data={"text": "a" * 60_000}).status_code == 400


def test_validate_endpoint_and_bad_body(client):
    r = client.post("/api/validate", json={"total": "abc"})
    assert r.status_code == 200 and r.get_json()["validation"]["overall"] == "Error"
    assert client.post("/api/validate", data="not json", content_type="text/plain").status_code == 400


def test_export_endpoint_returns_csv_download(client):
    r = client.post("/api/export", json={"vendor": "=cmd|' /C calc'!A0", "total": 10, "currency": "USD"})
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert "attachment" in r.headers["Content-Disposition"]
    assert "'=cmd" in r.get_data(as_text=True)


def test_export_refuses_invalid_data(client):
    assert client.post("/api/export", json={"total": "abc"}).status_code == 400
