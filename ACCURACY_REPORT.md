# Accuracy report (actual results from `python evaluate.py`)

| Field | Correct | Expected | Accuracy |
|---|---|---|---|
| vendor | 15 | 15 | 100.0% |
| invoice_number | 14 | 15 | 93.3% |
| invoice_date | 15 | 15 | 100.0% |
| due_date | 15 | 15 | 100.0% |
| currency | 15 | 15 | 100.0% |
| subtotal | 15 | 15 | 100.0% |
| tax | 15 | 15 | 100.0% |
| total | 15 | 15 | 100.0% |
| Line items (all 4 values right) | 40 | 41 | 97.6% |
| Quantity | 40 | 41 | 97.6% |
| Unit price | 40 | 41 | 97.6% |
| Line amount | 40 | 41 | 97.6% |
| Description | 40 | 41 | 97.6% |

Extraction method used: pdf_text: 8 files, ocr: 7 files

## Accuracy by source (all fields above combined)

| Source | Correct | Expected | Accuracy |
|---|---|---|---|
| Digital PDF (PyMuPDF) | 84 | 84 | 100.0% |
| Image / scanned PDF (OCR) | 75 | 77 | 97.4% |

## Validation result vs expected

| Invoice | Expected | Got | Match |
|---|---|---|---|
| invoice_01 | Valid | Valid | yes |
| invoice_02 | Valid | Valid | yes |
| invoice_03 | Valid | Valid | yes |
| invoice_04 | Valid | Valid | yes |
| invoice_05 | Valid | Valid | yes |
| invoice_06 | Valid | Valid | yes |
| invoice_07 | Valid | Valid | yes |
| invoice_08 | Valid | Warning | NO |
| invoice_09 | Error | Error | yes |
| invoice_10 | Error | Error | yes |
| invoice_11 | Warning | Warning | yes |
| invoice_12 | Warning | Error | NO |
| invoice_13 | Error | Error | yes |
| invoice_14 | Error | Error | yes |
| invoice_15 | Warning | Warning | yes |

Validation overall-status agreement: 13/15

## Mistakes found

- invoice_08 (ocr): invoice_number: expected 'KL-7719', got None
- invoice_12 (ocr): line 2: expected {'description': 'Banner 6x3ft', 'quantity': 1, 'unit_price': 980.0, 'amount': 980.0}, got {}
