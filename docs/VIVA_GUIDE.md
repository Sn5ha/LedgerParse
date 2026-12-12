# Viva Guide

## 1. The 30-second explanation

"Accounts-payable teams type invoice data by hand, which is slow and error-prone. My app takes an
invoice as a PDF, image, or pasted text; gets the text out (PyMuPDF for digital PDFs, Tesseract OCR for
images); finds the fields with regular expressions; puts them in a fixed Pydantic schema; and checks the
arithmetic with simple rules. A person reviews the result next to the original, fixes anything, re-runs
the checks, and exports a CSV. There is no AI model - every decision is a rule I can point to."

## 2. Data flow (one request)

1. **Browser** sends the file (or pasted text) to `POST /api/extract`.
2. **`app.py`** checks extension, real file signature and size; saves to a private temp folder.
3. **Text extraction**
   - PDF -> `pdf_extractor.py`: PyMuPDF reads words with positions; `layout.py` joins them into lines.
     If there is almost no text (a scan), each page is rendered to an image and OCR'd instead.
   - Image -> `ocr_extractor.py`: Pillow cleans it, Tesseract reads it; `layout.py` builds the lines.
   - Pasted text -> used as is.
4. **`data_extractor.py`** runs one small regex function per field -> a Python dict (unknown = `None`) plus a
   list of fields that need human review.
5. **`validator.py`** validates the dict with Pydantic, then runs the rule checks -> Valid/Warning/Error list.
6. **Browser** shows the original on the left, editable fields on the right, results below.
7. User edits -> **Revalidate** (`/api/validate`) -> **Export CSV** (`/api/export`, via `csv_exporter.py`).
8. The temp folder is deleted as soon as step 3 finishes.

## 3. Modules

### `extraction/pdf_extractor.py`
- **What:** gets text from a PDF.
- **Why:** digital PDFs already contain exact text - OCR would only add errors.
- **How:** `page.get_text("words")` gives each word with coordinates; `words_to_lines` groups them by height.
  If the result has fewer than 20 characters, the PDF is a scan, so render each page (`get_pixmap`) and OCR it.
- **Key functions:** `extract_text_from_pdf` returns `(text, "pdf_text" or "ocr")`.
- **Example:** `invoice_01.pdf` -> `pdf_text`; `invoice_08.pdf` (image only) -> `ocr`.

### `extraction/ocr_extractor.py`
- **What:** reads text from JPG/PNG with Tesseract.
- **Why:** photos and scans have no text layer.
- **How:** `preprocess` = grayscale + auto-contrast + enlarge if small. `image_to_data` returns each word with its
  position and confidence; words under confidence 30 are dropped as noise.
- **Key functions:** `preprocess`, `ocr_image`, `extract_text_from_image`.
- **Example:** a PNG of "Total Rs. 9,612.28" -> the text "Total   Rs. 9,612.28".

### `extraction/layout.py`
- **What:** turns positioned words into text lines.
- **Why:** a table row must stay on one line ("Widgets 4 10.00 40.00") for the regex to work.
- **How:** words with similar vertical centre = same row. A big horizontal gap becomes 3 spaces, so
  "ABC Supplies   INVOICE" (two columns) can be told apart from normal spacing.

### `extraction/data_extractor.py` (the heart of the project)
- **What:** finds every field with regular expressions.
- **Why:** transparent and explainable; no training data or paid API needed.
- **How:** `clean_text` -> list of lines. Then one function per field:
  `extract_vendor`, `extract_invoice_number`, `extract_dates`, `extract_currency`, `extract_subtotal`,
  `extract_tax`, `extract_total`, `extract_line_items`. Each looks for label variants
  (`Invoice No|Number|#`, `Tax|GST|VAT`, `Grand Total|Amount Due`...). Not found -> `None` (never guessed).
- **Uncertainty:** returns `review_fields` (e.g. vendor taken from the first header line is only a guess; a
  missing field; an invalid date).
- **Example:** line `Invoice No: INV-2041` matches `INVOICE_NO` -> `"INV-2041"`.
  Line `GST (18%)  Rs. 99.00` -> tax 99.0, rate 18.
- **Line items** use 3 patterns tried in order: `Description Qty Unit Amount`, `Qty Description Unit Amount`,
  `Description Qty Amount`.

### `validation/schemas.py`
- **What:** the fixed JSON schema as Pydantic models (`Invoice`, `LineItem`).
- **Why:** guarantees correct types (dates are real dates, numbers are numbers) and gives clear errors.
- **How:** "before" validators clean input: `"1,234.50"` -> `1234.5`, `""` -> `None`; dates must be `YYYY-MM-DD`.
- **Example:** `total: "abc"` -> error "Input should be a valid number".

### `validation/validator.py`
- **What:** the rule checks. Each check is its own small function, so they can be tested independently.
- **Checks:** `check_line_items` (qty x price = amount), `check_subtotal` (sum of lines), `check_tax`
  (rate x taxable amount), `check_total` (subtotal - discount + tax + shipping), `check_missing_fields`,
  `check_raw_dates`, `check_negative_values`.
- **Tolerance:** 0.02 for rounding. Discount and shipping are included only when the invoice shows them.
- **Not enough data?** the check is skipped and listed under "Not verified" - the invoice is not called wrong.
- **Example:** subtotal 55.00 + tax 5.50 = 60.50. If the printed total is 70.00 -> Error, expected 60.50,
  actual 70.00, difference +9.50.

### `export/csv_exporter.py`
- **What:** one CSV row per line item, with invoice fields repeated and the validation status.
- **Security:** `safe_text` adds `'` in front of text that starts with `= + - @`, so Excel cannot run it as a formula.

### `app.py`
- **What:** Flask routes `/`, `/api/extract`, `/api/validate`, `/api/export`; upload checks; error handling.
- **Key ideas:** magic-byte check, size limit, `TemporaryDirectory`, generic error messages, security headers.

### `static/script.js`
- **What:** drag and drop, calls the API, builds the editable form and results table.
- **Key idea:** only `textContent`/`.value` - never `innerHTML` - so invoice text cannot inject code.

## 4. Likely questions and short answers

**Why not use an LLM?** The brief forbids it, and rules are cheaper, offline, deterministic and explainable.
The cost is flexibility: only layouts I wrote rules for work.

**Why Regex is enough here?** Invoices label their fields with a small set of words; the sample set uses those.
It is *not* enough for arbitrary layouts - that is a stated limitation.

**Why both PyMuPDF and OCR?** Digital PDFs have exact text (100% on the samples). OCR is only for images and scans.

**How do you know the extraction is right?** `evaluate.py` compares extraction output with hand-defined
expected JSON for all 15 invoices and prints field accuracy. Expected JSON comes from the data used to *draw* each
invoice, not from the extractor.

**Is your accuracy realistic?** No - the rules were tuned on these same 15 synthetic invoices, so it is optimistic for
real invoices. A fair test would use unseen invoices.

**What does the validator do with an invoice that has no tax rate?** It cannot recompute tax, so it says
"not verified" instead of "error".

**Where can it fail?** OCR misreads (blur/tilt), unusual labels, wrapped descriptions, comma decimals, multi-invoice files.

**How would you improve it?** Add more label variants; support comma-decimal formats; deskew images; handle
multi-line descriptions; table detection; test on real unseen invoices; add login + rate limiting before public use.

**What are the security measures?** See README section 13: signature + extension check, size limit, temp folder with random
names and cleanup, Pydantic validation, CSV formula protection, CSP, no `innerHTML`, no secrets in the repo.

**Why no authentication?** The brief excludes it. For a public deployment it would be the first thing to add.

## 5. Demo script (about 5 minutes)

1. `invoice_01.pdf` - digital PDF: all Valid. Point to "Read with PDF text extraction".
2. `invoice_05.png` - image: "Read with OCR", same result quality. Show the "Show extracted text" box.
3. `invoice_09.pdf` - wrong total: red Error: expected total 10,970.46, printed total 11,020.46 (difference +50.00). Fix the number, **Revalidate** -> green.
4. `invoice_14.pdf` - invalid date 31/02/2026: red date error.
5. `invoice_11.pdf` - missing invoice number: yellow warning. Type one in, Revalidate.
6. `invoice_08.pdf` (scanned, tilted) - show a "Check"-marked field and explain human review.
7. **Export CSV**; open it: one row per line item.
8. Paste text from the README and extract.
