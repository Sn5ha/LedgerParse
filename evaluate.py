"""Field-level accuracy: run the REAL extraction on the 15 samples and compare
with samples/expected_json.   Usage:  python evaluate.py

Accuracy = correct fields / expected fields x 100.
A field whose expected value is null counts as correct only if we also return null.
"""
import glob
import json
import os
import re
import sys

from extraction.data_extractor import extract_invoice_fields
from extraction.ocr_extractor import extract_text_from_image
from extraction.pdf_extractor import extract_text_from_pdf
from validation.validator import validate_invoice

ROOT = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(ROOT, "samples")
HEADER_FIELDS = ["vendor", "invoice_number", "invoice_date", "due_date", "currency", "subtotal", "tax", "total"]


def same(a, b):
    """Compare two values: numbers within 0.005, text ignoring case/extra spaces."""
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.005
    norm = lambda v: re.sub(r"\s+", " ", str(v)).strip().lower()
    return norm(a) == norm(b)


def text_for(path):
    """Same routing as the app: PDF -> PyMuPDF (OCR fallback), image -> OCR."""
    if path.lower().endswith(".pdf"):
        return extract_text_from_pdf(path)
    return extract_text_from_image(path), "ocr"


def sample_files():
    files = sorted(glob.glob(os.path.join(SAMPLES, "invoices", "invoice_*.*")))
    return [(os.path.splitext(os.path.basename(f))[0], f) for f in files]


def run_all():
    """Extract every sample. Returns {name: {...}}."""
    results = {}
    for name, path in sample_files():
        text, method = text_for(path)
        invoice, review = extract_invoice_fields(text)
        results[name] = {"text": text, "method": method, "invoice": invoice, "review": review,
                         "validation": validate_invoice(invoice)}
    return results


def score(results):
    counts = {k: [0, 0] for k in HEADER_FIELDS + ["line_items", "quantity", "unit_price", "amount", "description"]}
    per_invoice = {}
    for name, r in results.items():
        with open(os.path.join(SAMPLES, "expected_json", name + ".json"), encoding="utf-8") as f:
            exp = json.load(f)
        got, wrong = r["invoice"], []
        for k in HEADER_FIELDS:
            counts[k][1] += 1
            if same(exp[k], got[k]):
                counts[k][0] += 1
            else:
                wrong.append(f"{k}: expected {exp[k]!r}, got {got[k]!r}")
        for i, e in enumerate(exp["line_items"]):
            g = got["line_items"][i] if i < len(got["line_items"]) else {}
            ok = {}
            for k in ("description", "quantity", "unit_price", "amount"):
                ok[k] = same(e[k], g.get(k))
                counts[k][1] += 1
                counts[k][0] += ok[k]
            counts["line_items"][1] += 1
            counts["line_items"][0] += all(ok.values())
            if not all(ok.values()):
                wrong.append(f"line {i+1}: expected {e}, got {g}")
        if len(got["line_items"]) > len(exp["line_items"]):
            wrong.append(f"{len(got['line_items']) - len(exp['line_items'])} extra line item(s) extracted")
        per_invoice[name] = wrong
    return counts, per_invoice


def validation_agreement(results):
    with open(os.path.join(SAMPLES, "expected_validation.json")) as f:
        exp = json.load(f)
    return {n: (exp[n]["overall"], r["validation"]["overall"]) for n, r in results.items()}


def report():
    results = run_all()
    counts, per_invoice = score(results)
    agree = validation_agreement(results)
    lines = ["# Accuracy report (actual results from `python evaluate.py`)", "",
             "| Field | Correct | Expected | Accuracy |", "|---|---|---|---|"]
    labels = {"line_items": "Line items (all 4 values right)", "quantity": "Quantity", "amount": "Line amount",
              "unit_price": "Unit price", "description": "Description"}
    for k, (ok, total) in counts.items():
        lines.append(f"| {labels.get(k, k)} | {ok} | {total} | {100 * ok / total:.1f}% |")
    by_method = {}
    for n, r in results.items():
        by_method.setdefault(r["method"], []).append(n)
    lines += ["", "Extraction method used: " + ", ".join(f"{m}: {len(v)} files" for m, v in by_method.items()), "",
              "## Accuracy by source (all fields above combined)", "", "| Source | Correct | Expected | Accuracy |", "|---|---|---|---|"]
    for method, names in by_method.items():
        sub_counts, _ = score({n: results[n] for n in names})
        ok = sum(c[0] for k, c in sub_counts.items() if k in HEADER_FIELDS + ["line_items"])
        total = sum(c[1] for k, c in sub_counts.items() if k in HEADER_FIELDS + ["line_items"])
        label = {"pdf_text": "Digital PDF (PyMuPDF)", "ocr": "Image / scanned PDF (OCR)"}.get(method, method)
        lines.append(f"| {label} | {ok} | {total} | {100 * ok / total:.1f}% |")
    lines += ["",
              "## Validation result vs expected", "", "| Invoice | Expected | Got | Match |", "|---|---|---|---|"]
    for n, (e, g) in agree.items():
        lines.append(f"| {n} | {e} | {g} | {'yes' if e == g else 'NO'} |")
    matches = sum(e == g for e, g in agree.values())
    lines += ["", f"Validation overall-status agreement: {matches}/{len(agree)}", "", "## Mistakes found", ""]
    any_wrong = False
    for n, w in per_invoice.items():
        for item in w:
            any_wrong = True
            lines.append(f"- {n} ({results[n]['method']}): {item}")
    if not any_wrong:
        lines.append("- none")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    out = report()
    print(out)
    with open(os.path.join(ROOT, "ACCURACY_REPORT.md"), "w", encoding="utf-8") as f:
        f.write(out)
