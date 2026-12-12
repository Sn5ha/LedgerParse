"""Flask backend: upload/paste -> extract -> validate -> edit -> export CSV."""
import logging
import os
import tempfile
import uuid

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request
from pydantic import ValidationError

load_dotenv()

from export.csv_exporter import invoice_to_csv  # noqa: E402
from extraction.data_extractor import extract_invoice_fields  # noqa: E402
from extraction.ocr_extractor import OCRError, extract_text_from_image  # noqa: E402
from extraction.pdf_extractor import extract_text_from_pdf  # noqa: E402
from validation.schemas import Invoice  # noqa: E402
from validation.validator import validate_invoice  # noqa: E402

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
MAX_TEXT_CHARS = 50_000
ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
# Log only events and error types - never invoice contents.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("invoice-extractor")


class UserError(Exception):
    """An error whose message is safe to show to the user."""


# ------------------------------------------------------------ security ----
@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob: data:; frame-src blob:; "
        "object-src blob:; style-src 'self'; script-src 'self'")
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def detect_file_type(head: bytes):
    """Check the real file signature (magic bytes), not just the file name."""
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None


# ------------------------------------------------------------- helpers ----
def text_from_upload(file_storage):
    """Validate the upload, save it to a private temp dir, extract text, clean up."""
    name = file_storage.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise UserError("Unsupported file type. Please upload a PDF, JPG, JPEG or PNG file.")
    head = file_storage.stream.read(8)
    file_storage.stream.seek(0)
    real = detect_file_type(head)
    if real is None or (real == "pdf") != (ext == "pdf"):
        raise UserError("The file content does not match its extension.")

    # TemporaryDirectory is deleted automatically, even if extraction fails.
    # The user's file name is never used on disk (random name instead).
    with tempfile.TemporaryDirectory(prefix="invoice_") as tmp:
        path = os.path.join(tmp, f"{uuid.uuid4().hex}.{real}")
        file_storage.save(path)
        if real == "pdf":
            return extract_text_from_pdf(path)
        return extract_text_from_image(path), "ocr"


def get_json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise UserError("Request body must be a JSON object.")
    return data


# -------------------------------------------------------------- routes ----
@app.get("/")
def index():
    return render_template("index.html", max_mb=MAX_UPLOAD_MB)


@app.post("/api/extract")
def api_extract():
    upload = request.files.get("file")
    pasted = (request.form.get("text") or "").strip()
    if upload and upload.filename:
        text, method = text_from_upload(upload)
        source = "file"
    elif pasted:
        if len(pasted) > MAX_TEXT_CHARS:
            raise UserError(f"Pasted text is too long (limit {MAX_TEXT_CHARS} characters).")
        text, method, source = pasted, "pasted_text", "text"
    else:
        raise UserError("Please upload a file or paste invoice text.")

    if len(text.strip()) < 10:
        raise UserError("No readable text was found in the document. Try a clearer file or paste the text.")

    invoice, review_fields = extract_invoice_fields(text)
    log.info("extracted source=%s method=%s items=%d", source, method, len(invoice["line_items"]))
    return jsonify({
        "invoice": invoice, "review_fields": review_fields, "method": method,
        "raw_text": text[:MAX_TEXT_CHARS], "validation": validate_invoice(invoice),
    })


@app.post("/api/validate")
def api_validate():
    return jsonify({"validation": validate_invoice(get_json_body())})


@app.post("/api/export")
def api_export():
    data = get_json_body()
    report = validate_invoice(data)
    try:
        invoice = Invoice.model_validate(data)
    except ValidationError:
        raise UserError("Some fields are invalid. Fix the errors and run validation before exporting.")
    # utf-8-sig adds a BOM so Excel shows symbols such as ₹ correctly
    body = invoice_to_csv(invoice, report["overall"]).encode("utf-8-sig")
    return Response(body, mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="invoice.csv"'})


# ------------------------------------------------------ error handling ----
@app.errorhandler(UserError)
@app.errorhandler(OCRError)
def handle_user_error(err):
    return jsonify({"error": str(err)}), 400


@app.errorhandler(413)
def too_large(_):
    return jsonify({"error": f"File is too large (maximum {MAX_UPLOAD_MB} MB)."}), 413


@app.errorhandler(404)
def not_found(_):
    return jsonify({"error": "Not found."}), 404


@app.errorhandler(Exception)
def handle_unexpected(err):
    if hasattr(err, "code") and isinstance(err.code, int) and err.code < 500:
        return jsonify({"error": getattr(err, "description", "Bad request.")}), err.code
    log.error("unexpected error: %s", type(err).__name__)  # type only, no document content
    return jsonify({"error": "Something went wrong while processing the invoice."}), 500


if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")),
            debug=os.getenv("FLASK_DEBUG", "0") == "1")
