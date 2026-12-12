# Invoice and Receipt Data Extraction using OCR and Rule-Based Validation

A small Flask web app that reads an invoice (PDF, image, or pasted text), pulls out the key
fields with OCR and regular expressions, checks the arithmetic with simple rules, lets a human
correct the result, and exports it to CSV.

**No LLM, no paid API, no machine learning, no database.** Everything runs locally.

> Status: built and tested locally. It has **not** been deployed anywhere, and no GitHub
> repository has been published from this project yet.

## 1. Problem statement

Accounts-payable teams type invoice data into accounting systems by hand. Invoices come in many
layouts, and sometimes the totals are simply wrong. Manual entry is slow and error-prone.

## 2. Objectives

1. Upload a PDF/image invoice, or paste its text.
2. Extract the important fields automatically and return them as structured JSON.
3. Validate the data; report missing fields and wrong calculations.
4. Show the original invoice next to the extracted data, and let the user edit and revalidate.
5. Export the reviewed data to CSV.

## 3. Features

| Area | What it does |
|---|---|
| Input | PDF, JPG, JPEG, PNG upload (drag and drop) or pasted text |
| Text extraction | PyMuPDF for digital PDFs; Tesseract OCR for images and scanned PDFs (automatic fallback if a PDF has no text) |
| Field extraction | Vendor, invoice number, invoice/due date, currency, line items, subtotal, tax (+rate), discount, shipping, total |
| Schema | Fixed Pydantic model; missing values are `null`, never invented |
| Validation | Line items, subtotal, tax, total, missing fields, invalid dates, negative values - each with status, expected, actual, difference, explanation |
| Review UI | Original on the left, editable fields on the right; uncertain fields highlighted "Check"; Revalidate button |
| Export | CSV, one row per line item, protected against CSV formula injection |

## 4. Technology stack and why

| Component | Technology | Why this choice |
|---|---|---|
| Language | Python | Best ecosystem for text/OCR work; readable for a student project |
| Backend | Flask | Tiny, easy to explain; we need only 4 routes, so Django would be overkill |
| Frontend | HTML, CSS, plain JavaScript | One page with two views; a framework adds complexity without benefit |
| PDF text | PyMuPDF | Fast, gives word positions (used to rebuild table rows) and can render pages for OCR |
| OCR | Tesseract (pytesseract) | Free, runs offline, good enough for clean printed invoices |
| Images | Pillow | Basic clean-up (grayscale, contrast, enlarge) before OCR |
| Extraction | Python `re` | Transparent and explainable: you can read exactly why a field was found. Fully deterministic, free, offline. Trade-off: only handles layouts we wrote rules for |
| Validation | Pydantic + plain functions | Pydantic enforces types/dates/numbers; arithmetic rules are small independent functions |
| Export | `csv` module | Built in, no dependency |

## 5. Architecture

```
 Browser (index.html + script.js)
     |  upload file / paste text
     v
 Flask  app.py  --- checks: extension, real file signature, size ---+
     |                                                              |
     |  PDF ----> pdf_extractor.py (PyMuPDF) --no text?--+          |
     |  Image ---> ocr_extractor.py (Pillow + Tesseract) <+         |
     |  Pasted text ----------------------------------+            |
     v                                                v            |
 data_extractor.py   (regex rules  ->  fixed dict, null if unknown)  |
     v                                                              |
 schemas.py (Pydantic)  ->  validator.py (7 rule checks)            |
     v                                                              |
 JSON  ->  browser: editable form + Valid/Warning/Error table <-----+
     |  user edits -> POST /api/validate  (re-check)
     |  Export     -> POST /api/export    -> csv_exporter.py -> invoice.csv
```

Uploaded files live only in a private temporary folder that is deleted right after extraction.

## 6. Folder structure

```
invoice-data-extractor/
├── app.py                   Flask routes, upload checks, error handling
├── evaluate.py              field-level accuracy over the 15 samples
├── extraction/
│   ├── layout.py            words -> text lines (keeps table rows together)
│   ├── pdf_extractor.py     PyMuPDF text, OCR fallback for scanned PDFs
│   ├── ocr_extractor.py     Pillow + Tesseract
│   └── data_extractor.py    all regex extraction functions
├── validation/
│   ├── schemas.py           Pydantic models (fixed JSON schema)
│   └── validator.py         rule-based checks
├── export/csv_exporter.py   CSV + formula-injection protection
├── templates/index.html     the single page (upload view + review view)
├── static/                  style.css, script.js
├── samples/
│   ├── generate_samples.py  creates the 15 invoices + expected files
│   ├── invoices/            8 digital PDFs, 1 scanned PDF, 4 PNG, 2 JPG
│   ├── expected_json/       what is really printed on each invoice
│   └── expected_validation.json
├── tests/                   89 pytest tests
├── docs/                    VIVA_GUIDE.md, EVALUATION_CHECKLIST.md
├── ACCURACY_REPORT.md       output of evaluate.py
├── requirements.txt, requirements-dev.txt, .env.example, .gitignore
└── Procfile, Dockerfile     deployment
```

## 7. Installation

Requires Python 3.10+ and the Tesseract OCR program.

```bash
git clone <your-repo-url> invoice-data-extractor
cd invoice-data-extractor
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
```

### Installing Tesseract OCR

| OS | Command |
|---|---|
| Ubuntu / Debian | `sudo apt install tesseract-ocr` |
| macOS | `brew install tesseract` |
| Windows | Install from <https://github.com/UB-Mannheim/tesseract/wiki>, then either add it to PATH or set `TESSERACT_CMD` in `.env` |

Check with `tesseract --version`.

## 8. Run the app

```bash
python app.py
```

Open <http://127.0.0.1:5000>. Try the files in `samples/invoices/`.

## 9. Run the tests and the accuracy report

```bash
python -m pytest -q          # 89 tests
python evaluate.py           # prints and writes ACCURACY_REPORT.md
python samples/generate_samples.py   # optional: regenerate the 15 samples
```

## 10. Sample input and output

Pasted text:

```
ABC Supplies
Invoice No: INV-2041   Date: 18 Nov 2026
Widgets 4 10.00 40.00
Cables 2 7.50 15.00
Subtotal Rs. 55.00
GST (10%) Rs. 5.50
Grand Total Rs. 60.50
```

Extracted JSON:

```json
{
  "vendor": "ABC Supplies", "invoice_number": "INV-2041", "invoice_date": "2026-11-18",
  "due_date": null, "currency": "INR",
  "line_items": [
    {"description": "Widgets", "quantity": 4, "unit_price": 10.0, "amount": 40.0},
    {"description": "Cables", "quantity": 2, "unit_price": 7.5, "amount": 15.0}
  ],
  "subtotal": 55.0, "tax": 5.5, "total": 60.5,
  "tax_rate": 10.0, "discount": null, "shipping": null
}
```

Validation (each row also shows expected / actual / difference): line 1 Valid, line 2 Valid,
subtotal Valid, tax Valid, total Valid. If the total were 70.00, the Total check would be
**Error**: expected 60.50, actual 70.00, difference +9.50.

## 11. Accuracy results (actual, from `python evaluate.py`)

Accuracy = correct fields / expected fields x 100. A field that is `null` in the expected
file counts as correct only if the extractor also returns `null`. Line-item fields are
compared by position.

| Field | Correct | Expected | Accuracy |
|---|---|---|---|
| Vendor | 15 | 15 | 100.0% |
| Invoice number | 14 | 15 | 93.3% |
| Invoice date | 15 | 15 | 100.0% |
| Due date | 15 | 15 | 100.0% |
| Currency | 15 | 15 | 100.0% |
| Subtotal | 15 | 15 | 100.0% |
| Tax | 15 | 15 | 100.0% |
| Total | 15 | 15 | 100.0% |
| Line items (all 4 values right) | 39 | 41 | 95.1% |
| Quantity | 40 | 41 | 97.6% |
| Line amount | 40 | 41 | 97.6% |
| Unit price | 40 | 41 | 97.6% |
| Description | 39 | 41 | 95.1% |

By source: digital PDFs 84/84 (100%); OCR images and the scanned PDF 74/77 (96.1%).
Validation overall status matched the expected status for 13 of 15 invoices.

**The 3 mistakes are all OCR misreads**, and they are worth knowing for the demo:
`invoice_06` reads "1kg" as "1lkg"; `invoice_08` (the tilted, blurred scanned PDF) loses its
invoice number; `invoice_12` (blurred JPG) misreads a quantity so one line item is dropped, which the
validator then correctly reports as a subtotal error. In the app those show up as fields marked
"Check" or as validation warnings/errors - the human-review step is doing its job.

**Important honesty note:** the 15 invoices were created by the same project, and the regex
rules were written and tuned against them. The numbers above therefore describe how well the rules
fit *this* dataset. They are not a prediction for real-world invoices, where accuracy will be lower.

## 12. Limitations

- Regex rules cover the label styles of the sample set (e.g. "Invoice No / Bill No / Invoice #",
  "Tax / GST / VAT", "Total / Grand Total / Amount Due"). Unusual layouts will give `null` or
  wrong values - this is **not** universal invoice understanding.
- Numbers must use `.` for decimals (`1,234.50`). Unit price and amount in a line item must have
  decimals (`10.00`). Descriptions that wrap over several lines, receipt lines with only a price
  and no quantity, and "unit of measure" columns are not supported.
- Slash dates are read day-first (18/11/2026 = 18 Nov). `$` is assumed to be USD.
- Tax is checked as `rate% x (subtotal - discount)`. If an invoice shows a tax amount but no rate, the tax is
  listed under "Not verified" rather than marked wrong.
- One invoice per file; only the first 5 PDF pages are read.
- OCR quality depends on the image: blur, tilt, noise and tiny text cause misreads (see section 11).
- The UI was tested with Flask's test client and a simulated browser (jsdom), not in every real browser. The PDF
  preview uses the browser's built-in viewer, which some mobile browsers do not show (a link to open it is provided).
- There is deliberately no login, rate limiting or database. Do not expose this app to the public internet as is.

## 13. Security decisions

| Decision | Where | Why |
|---|---|---|
| Extension **and** file-signature check (`%PDF`, PNG, JPEG magic bytes) | `app.py` | A renamed `.exe` or text file is rejected even if it is called `.pdf` |
| Size limit (`MAX_UPLOAD_MB`, default 10) | `app.py` | Stops huge uploads; returns a clean 413 |
| Random file name inside `tempfile.TemporaryDirectory` | `app.py` | The user's file name is never used on disk (no path tricks); the folder is deleted even if extraction fails |
| PDF page limit, Pillow pixel limit, OCR timeout | extractors | Protects against decompression bombs and very slow documents |
| Input validation on every endpoint | `app.py`, `schemas.py` | JSON must be an object; Pydantic checks types, dates, numbers |
| CSV formula-injection protection | `csv_exporter.py` | Text starting with `= + - @` gets a leading `'` so Excel shows it as text |
| No `innerHTML`; strict Content-Security-Policy; `nosniff` | `script.js`, `app.py` | Invoice text is shown with `textContent`, so it cannot inject HTML/JS |
| Generic error messages, logs contain no invoice text | `app.py` | No stack traces or personal/financial data leak |
| Configuration through environment variables, `.env.example`, `.gitignore` | repo root | No secrets in the repo (the app needs none); `.env` is ignored |
| Debug off by default, binds to 127.0.0.1 | `app.py` | Debug mode would expose an interactive console |

## 14. Deployment

The app is a standard WSGI app, so it runs under gunicorn. Tesseract is a system program, so the
host must have it installed.

**Option A - a Linux server / VM with Tesseract installed**

```bash
sudo apt install tesseract-ocr
pip install -r requirements.txt
gunicorn app:app --bind 0.0.0.0:8000 --workers 2 --timeout 120
```
(`Procfile` contains the same command for hosts that read one.)

**Option B - Docker (the simplest way to get Tesseract on a managed host)**

```bash
docker build -t invoice-extractor .
docker run -p 8000:8000 --env-file .env invoice-extractor
```

Put it behind HTTPS (a reverse proxy or your host's TLS) and add authentication/rate limiting
before using it with real invoices. These deployment files were written but **not executed in the
development sandbox** (gunicorn was run and checked; the Docker image was not built).

## 15. Project documents

- [`docs/VIVA_GUIDE.md`](docs/VIVA_GUIDE.md) - module-by-module explanation, data flow, likely viva questions.
- [`docs/EVALUATION_CHECKLIST.md`](docs/EVALUATION_CHECKLIST.md) - the 100-mark rubric checklist.
- [`ACCURACY_REPORT.md`](ACCURACY_REPORT.md) - full evaluation output including each mistake.
