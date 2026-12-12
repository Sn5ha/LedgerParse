"""Regex-based field extraction from plain invoice text.

How it works (important for the viva):
  1. Clean the text into a list of non-empty lines.
  2. Each field has its own small function that looks for a label
     ("Invoice No", "Grand Total", ...) with a regular expression.
  3. If a field is not found we return None - we never invent a value.
  4. Fields we are unsure about are listed in `review_fields`.

This is NOT universal invoice understanding. It handles the common label
variations used by the 15 sample invoices (see README "Limitations").
"""
import re
from datetime import datetime

# ------------------------------------------------------------ helpers ----
CURRENCY_MARK = re.compile(r"(?<![A-Za-z])(?:₹|\$|€|£|Rs\.?|INR|USD|EUR|GBP)\s*(?=[\d\-])", re.I)
CURRENCY_SUFFIX = re.compile(r"(?<=\d)\s*(?:INR|USD|EUR|GBP)\b", re.I)
PERCENT = re.compile(r"\d+(?:\.\d+)?\s*%")
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

DATE_RE = (r"(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}"
           r"|\d{1,2}\s+[A-Za-z]{3,9}\.?,?\s+\d{4}|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4})")


def clean_text(text: str):
    """Return a list of tidy, non-empty lines.

    3+ spaces (or a tab) mean "a new column" and are kept as exactly 3 spaces;
    shorter runs of spaces are collapsed to one.
    """
    text = text.replace("\xa0", " ").replace("−", "-").replace("–", "-")
    lines = []
    for line in text.splitlines():
        columns = re.split(r" {3,}|\t+", line.strip())
        columns = [re.sub(r" {2,}", " ", c).strip() for c in columns if c.strip()]
        if columns:
            lines.append("   ".join(columns))
    return lines


def strip_currency(line: str) -> str:
    """Remove currency symbols/codes next to numbers so numbers are easy to match."""
    return CURRENCY_SUFFIX.sub("", CURRENCY_MARK.sub("", line))


def to_float(token: str):
    try:
        return float(token.replace(",", ""))
    except ValueError:
        return None


def numbers_in(line: str):
    """All numbers on a line, ignoring percentages like '18%'."""
    line = PERCENT.sub(" ", strip_currency(line))
    return [to_float(t) for t in NUMBER.findall(line)]


def parse_date(token: str):
    """Convert many date styles to YYYY-MM-DD. Returns None if impossible/invalid."""
    text = token.strip()
    if re.search(r"[A-Za-z]", text):
        text = re.sub(r"[,.]", " ", text)
        words = [w for w in text.split() if w]
        # keep only the first 3 letters of the month name ("November" -> "Nov")
        words = [w[:3].title() if w[:3].lower() in MONTHS else w for w in words]
        text = " ".join(words)
        formats = ["%d %b %Y", "%b %d %Y"]
    else:
        formats = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"]  # day first (India/UK)
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def number_or_int(value):
    """4.0 -> 4 so JSON looks natural; keep real decimals."""
    if value is not None and float(value).is_integer():
        return int(value)
    return value


# ------------------------------------------------------- field functions ----
VENDOR_LABEL = re.compile(r"^\W*(?:vendor|supplier|seller|sold\s+by|billed\s+by|from)\s*[:\-]\s*(.+)$", re.I)
VENDOR_SKIP = re.compile(
    r"^\W*(?:tax\s+invoice|invoice|bill\b|receipt|statement|credit\s+note|proforma|original|page\b)"
    r"|@|www\.|http|\bphone\b|\btel\b|\bgstin\b|\bdate\b", re.I)


def extract_vendor(lines):
    """Returns (vendor, certain). Labelled vendor = certain; first header line = a guess."""
    for line in lines:
        m = VENDOR_LABEL.match(line)
        if m:
            return m.group(1).split("   ")[0].strip(), True  # stop at a column gap
    for line in lines[:8]:
        # a wide gap means a second column on the same row ("Vendor     INVOICE"):
        # the vendor name is the left-most column
        first_column = line.split("   ")[0].strip()
        if VENDOR_SKIP.search(first_column) or len(re.findall(r"[A-Za-z]", first_column)) < 3:
            continue
        return first_column, False
    return None, False


INVOICE_NO = re.compile(
    r"(?:invoice|inv|bill|receipt)\s*(?:no\.?|number|num|#)[\s:#\-.]*"
    r"(?P<num>(?=[A-Z0-9\-/]*\d)[A-Z0-9][A-Z0-9\-/]{2,})", re.I)
INVOICE_NO_COLON = re.compile(r"\binvoice\s*[:#]\s*(?P<num>(?=[A-Z0-9\-/]*\d)[A-Z0-9][A-Z0-9\-/]{2,})", re.I)


def extract_invoice_number(lines):
    for line in lines:
        m = INVOICE_NO.search(line) or INVOICE_NO_COLON.search(line)
        if m:
            return m.group("num")
    return None


def extract_dates(lines):
    """Returns (invoice_date, due_date, review_notes). Invalid dates are kept as raw text."""
    invoice_date = due_date = None
    review = []
    due_re = re.compile(r"\b(?:due\s*date|payment\s*due|due\s*on|due)\b\s*[:\-]?\s*" + DATE_RE, re.I)
    inv_re = re.compile(r"\b(?:invoice\s*date|issue\s*date|date\s*of\s*issue|billing\s*date|date)\b\s*[:\-]?\s*" + DATE_RE, re.I)
    for line in lines:
        m = due_re.search(line)
        if m and due_date is None:
            due_date = parse_date(m.group(1)) or m.group(1)
            if parse_date(m.group(1)) is None:
                review.append("due_date")
            continue
        m = inv_re.search(line)
        if m and "due" not in line.lower() and invoice_date is None:
            invoice_date = parse_date(m.group(1)) or m.group(1)
            if parse_date(m.group(1)) is None:
                review.append("invoice_date")
    if invoice_date is None:  # fallback: first date-looking text on a non-due line
        for line in lines:
            m = re.search(DATE_RE, line)
            if m and "due" not in line.lower():
                invoice_date = parse_date(m.group(1)) or m.group(1)
                review.append("invoice_date")  # a guess -> human review
                break
    return invoice_date, due_date, review


def extract_currency(text: str):
    code = re.search(r"\b(INR|USD|EUR|GBP)\b", text)
    if code:
        return code.group(1)
    if re.search(r"₹|(?<![A-Za-z])Rs\.?\s*\d", text):
        return "INR"
    if "€" in text:
        return "EUR"
    if "£" in text:
        return "GBP"
    if "$" in text:
        return "USD"  # '$' could also be CAD/AUD - see Limitations
    return None


SUMMARY_START = re.compile(
    r"^\W*(?:sub[\s\-]?total|total|grand|tax|gst|vat|cgst|sgst|igst|sales\s+tax|discount|shipping|"
    r"delivery|freight|handling|amount|balance|paid|payment|less|net\s+payable)\b", re.I)


def labelled_amount(lines, label_re):
    """Amount on the last line that starts with the label, e.g. 'Subtotal  55.00'."""
    pattern = re.compile(r"^\W*(?:" + label_re + r")", re.I)
    found = None
    for line in lines:
        if pattern.match(line):
            nums = numbers_in(line)
            if nums:
                found = nums[-1]
    return found


def extract_subtotal(lines):
    return labelled_amount(lines, r"sub[\s\-]?total")


def extract_total(lines):
    """Try the most specific labels first."""
    for label in (r"grand\s+total",
                  r"total(?!\s*(?:tax|qty|quantity|discount|items|gst|vat|cgst|sgst))",
                  r"amount\s+due", r"balance\s+due", r"net\s+payable"):
        value = labelled_amount(lines, label)
        if value is not None:
            return value
    return None


TAX_LINE = re.compile(r"^\W*(?:sales\s+tax|service\s+tax|tax|gst|vat|cgst|sgst|igst)\b", re.I)
TAX_SKIP = re.compile(r"invoice|\bno\b|number|\breg|\bid\b|#|gstin", re.I)


def extract_tax(lines):
    """Returns (tax_amount, tax_rate). Several tax lines (CGST + SGST) are added together."""
    amounts, rates = [], []
    for line in lines:
        if not TAX_LINE.match(line) or TAX_SKIP.search(line):
            continue
        nums = numbers_in(line)
        if len(nums) != 1:  # a tax line has exactly one amount; more means a line item
            continue
        amounts.append(nums[0])
        pct = PERCENT.search(line)
        rates.append(float(pct.group(0).replace("%", "")) if pct else None)
    if not amounts:
        return None, None
    rate = sum(rates) if all(r is not None for r in rates) else None
    return round(sum(amounts), 2), rate


def extract_extra_charge(lines, label_re):
    """Discount or shipping: returned as a positive number."""
    value = labelled_amount(lines, label_re)
    return abs(value) if value is not None else None


# Line-item patterns (tried in this order). unit/amount must have decimals.
_AMT = r"-?[\d,]+\.\d{1,2}"
_QTY = r"\d+(?:\.\d)?"
LINE_PATTERNS = [
    # Description  Qty  Unit price  Amount      (also "Qty x Unit")
    re.compile(rf"^(?:\d{{1,2}}[.)]?\s+)?(?P<desc>[A-Za-z].*?)\s+(?P<qty>{_QTY})\s*[x×@]?\s+(?P<unit>{_AMT})\s+(?P<amt>{_AMT})$"),
    # Qty  Description  Unit price  Amount
    re.compile(rf"^(?P<qty>\d+)\s*[x×]?\s+(?P<desc>[A-Za-z].*?)\s+(?P<unit>{_AMT})\s+(?P<amt>{_AMT})$"),
    # Description  Qty  Amount            (no unit price column)
    re.compile(rf"^(?:\d{{1,2}}[.)]?\s+)?(?P<desc>[A-Za-z].*?)\s+(?P<qty>{_QTY})\s+(?P<amt>{_AMT})$"),
]


def extract_line_items(lines):
    items = []
    for raw in lines:
        if SUMMARY_START.match(raw):
            continue
        line = strip_currency(raw)
        for pattern in LINE_PATTERNS:
            m = pattern.match(line)
            if m:
                g = m.groupdict()
                items.append({
                    "description": g["desc"].strip(" -:|"),
                    "quantity": number_or_int(to_float(g["qty"])),
                    "unit_price": to_float(g["unit"]) if g.get("unit") else None,
                    "amount": to_float(g["amt"]),
                })
                break
    return items


# ---------------------------------------------------------- main entry ----
def extract_invoice_fields(text: str):
    """Text in -> (invoice dict following the fixed schema, list of fields to review)."""
    lines = clean_text(text)
    review = []

    vendor, certain = extract_vendor(lines)
    if vendor and not certain:
        review.append("vendor")  # first header line is only a guess
    invoice_date, due_date, date_review = extract_dates(lines)
    review += date_review
    tax, tax_rate = extract_tax(lines)

    invoice = {
        "vendor": vendor,
        "invoice_number": extract_invoice_number(lines),
        "invoice_date": invoice_date,
        "due_date": due_date,
        "currency": extract_currency(text),
        "line_items": extract_line_items(lines),
        "subtotal": extract_subtotal(lines),
        "tax": tax,
        "total": extract_total(lines),
        "tax_rate": tax_rate,
        "discount": extract_extra_charge(lines, r"discount|less\b"),
        "shipping": extract_extra_charge(lines, r"shipping|delivery|freight|handling"),
    }
    for field in ("vendor", "invoice_number", "invoice_date", "currency", "subtotal", "total"):
        if invoice[field] is None and field not in review:
            review.append(field)
    if not invoice["line_items"]:
        review.append("line_items")
    return invoice, review
