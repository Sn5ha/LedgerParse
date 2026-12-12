"""Rule-based validation. Each check is a small independent function.

A check returns a dict:
    {"check", "status", "expected", "actual", "difference", "message"}
status is one of: "Valid", "Warning", "Error".
If a check cannot be performed (not enough data) it adds a note to the
"skipped" list instead of guessing - the invoice is NOT marked incorrect.
"""
from datetime import datetime

from pydantic import ValidationError

from .schemas import Invoice

VALID, WARNING, ERROR = "Valid", "Warning", "Error"
TOLERANCE = 0.02  # allowed rounding difference (currency units)

DATE_FIELDS = ("invoice_date", "due_date")
REQUIRED_FIELDS = {  # field -> status used when missing
    "vendor": WARNING,
    "invoice_number": WARNING,
    "invoice_date": WARNING,
    "total": ERROR,
}
RECOMMENDED_FIELDS = ("currency", "subtotal")


def _result(check, status, message, expected=None, actual=None):
    diff = None
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        diff = round(actual - expected, 2)
    return {
        "check": check, "status": status,
        "expected": None if expected is None else round(expected, 2),
        "actual": None if actual is None else round(actual, 2),
        "difference": diff, "message": message,
    }


def _close(a, b, tol=TOLERANCE):
    return abs(a - b) <= tol


# --------------------------------------------------------------- checks ----
def check_missing_fields(inv: Invoice, skip=()):
    """`skip` = fields already reported as invalid (don't also call them missing)."""
    results = []
    missing_required = [f for f in REQUIRED_FIELDS if f not in skip and getattr(inv, f) in (None, "")]
    for field in missing_required:
        results.append(_result(f"Missing field: {field}", REQUIRED_FIELDS[field],
                               f"'{field}' was not found. Please enter it."))
    for field in RECOMMENDED_FIELDS:
        if getattr(inv, field) is None:
            results.append(_result(f"Missing field: {field}", WARNING,
                                   f"'{field}' was not found."))
    if not inv.line_items:
        results.append(_result("Missing field: line_items", WARNING,
                               "No line items were found."))
    if not results:
        results.append(_result("Required fields", VALID, "All important fields are present."))
    return results


def check_dates(inv: Invoice):
    """Invalid date *text* is caught earlier (see check_raw_dates)."""
    if inv.invoice_date and inv.due_date:
        if inv.due_date < inv.invoice_date:
            return [_result("Due date", WARNING, "Due date is earlier than the invoice date.")]
        return [_result("Due date", VALID, "Due date is on or after the invoice date.")]
    return []


def check_raw_dates(raw: dict):
    """Find date strings that are not real YYYY-MM-DD dates (e.g. 2026-02-31)."""
    results, cleaned = [], dict(raw)
    for field in DATE_FIELDS:
        value = raw.get(field)
        if value in (None, ""):
            continue
        try:
            datetime.strptime(str(value).strip(), "%Y-%m-%d")
        except ValueError:
            results.append(_result(f"Date: {field}", ERROR,
                                   f"'{value}' is not a valid date (use YYYY-MM-DD)."))
            cleaned[field] = None  # let the other checks keep running
    return results, cleaned


def check_negative_values(inv: Invoice):
    bad = []
    for name in ("subtotal", "tax", "total", "discount", "shipping"):
        v = getattr(inv, name)
        if v is not None and v < 0:
            bad.append(f"{name} = {v}")
    for i, item in enumerate(inv.line_items, 1):
        for name in ("quantity", "unit_price", "amount"):
            v = getattr(item, name)
            if v is not None and v < 0:
                bad.append(f"line {i} {name} = {v}")
    if bad:
        return [_result("Negative values", WARNING, "Suspicious negative value(s): " + "; ".join(bad))]
    return [_result("Negative values", VALID, "No negative quantities, prices or amounts.")]


def check_line_items(inv: Invoice, skipped: list):
    results = []
    for i, it in enumerate(inv.line_items, 1):
        name = f"Line {i}: quantity x unit price"
        if None in (it.quantity, it.unit_price, it.amount):
            skipped.append(f"Line {i}: needs quantity, unit price and amount to be verified.")
            continue
        expected = it.quantity * it.unit_price
        # Allow slightly more tolerance when the quantity is fractional.
        tol = TOLERANCE if float(it.quantity).is_integer() else 0.05
        if _close(expected, it.amount, tol):
            results.append(_result(name, VALID, "Line amount matches.", expected, it.amount))
        else:
            results.append(_result(name, ERROR,
                                   f"{it.quantity:g} x {it.unit_price:.2f} does not equal the line amount.",
                                   expected, it.amount))
    return results


def check_subtotal(inv: Invoice, skipped: list):
    if not inv.line_items or inv.subtotal is None:
        skipped.append("Subtotal: needs line items and a subtotal.")
        return []
    amounts = [it.amount for it in inv.line_items]
    if None in amounts:
        skipped.append("Subtotal: some line items have no amount.")
        return []
    expected = sum(amounts)
    if _close(expected, inv.subtotal):
        return [_result("Subtotal", VALID, "Sum of line amounts matches the subtotal.", expected, inv.subtotal)]
    return [_result("Subtotal", ERROR, "Sum of line amounts differs from the subtotal.", expected, inv.subtotal)]


def check_tax(inv: Invoice, skipped: list):
    if inv.tax is None:
        return []
    if inv.tax_rate is None or inv.subtotal is None:
        skipped.append("Tax: no tax rate on the invoice, so the tax amount was not recomputed.")
        return []
    base = inv.subtotal - (inv.discount or 0)  # tax is charged after discount
    expected = base * inv.tax_rate / 100
    if _close(expected, inv.tax, 0.05):
        return [_result("Tax", VALID, f"Tax matches {inv.tax_rate:g}% of the taxable amount.", expected, inv.tax)]
    return [_result("Tax", ERROR, f"Tax does not equal {inv.tax_rate:g}% of the taxable amount.", expected, inv.tax)]


def check_total(inv: Invoice, skipped: list):
    if inv.total is None or inv.subtotal is None:
        skipped.append("Total: needs a subtotal and a total.")
        return []
    expected = inv.subtotal - (inv.discount or 0) + (inv.tax or 0) + (inv.shipping or 0)
    parts = "subtotal"
    if inv.discount: parts += " - discount"
    if inv.tax: parts += " + tax"
    if inv.shipping: parts += " + shipping"
    if _close(expected, inv.total, 0.05):
        return [_result("Total", VALID, f"{parts} = total.", expected, inv.total)]
    # If no tax was found, the mismatch may be a missed tax line: warn only.
    status = WARNING if inv.tax is None else ERROR
    note = " (no tax value was found - it may be missing)" if inv.tax is None else ""
    return [_result("Total", status, f"{parts} does not equal the total{note}.", expected, inv.total)]


# ------------------------------------------------------------ main entry ----
def overall_status(checks):
    statuses = {c["status"] for c in checks}
    return ERROR if ERROR in statuses else WARNING if WARNING in statuses else VALID


def validate_invoice(raw: dict) -> dict:
    """Validate a raw invoice dict. Returns {"overall", "checks", "skipped"}."""
    checks, skipped = [], []
    date_checks, cleaned = check_raw_dates(raw)
    checks += date_checks
    try:
        inv = Invoice.model_validate(cleaned)
    except ValidationError as exc:
        for err in exc.errors():
            where = ".".join(str(p) for p in err["loc"])
            checks.append(_result(f"Format: {where}", ERROR, err["msg"]))
        return {"overall": ERROR, "checks": checks, "skipped": skipped}

    invalid_dates = [f for f in DATE_FIELDS if cleaned.get(f) is None and raw.get(f) not in (None, "")]
    checks += check_missing_fields(inv, skip=invalid_dates)
    checks += check_dates(inv)
    checks += check_negative_values(inv)
    checks += check_line_items(inv, skipped)
    checks += check_subtotal(inv, skipped)
    checks += check_tax(inv, skipped)
    checks += check_total(inv, skipped)
    return {"overall": overall_status(checks), "checks": checks, "skipped": skipped}
