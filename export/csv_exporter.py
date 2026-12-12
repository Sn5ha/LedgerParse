"""CSV export using Python's csv module (one row per line item)."""
import csv
import io

from validation.schemas import Invoice

COLUMNS = [
    "vendor", "invoice_number", "invoice_date", "due_date", "currency",
    "subtotal", "tax", "tax_rate", "discount", "shipping", "total",
    "line_number", "item_description", "quantity", "unit_price", "line_amount",
    "validation_status",
]
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_text(value):
    """CSV formula-injection protection.

    Excel/Sheets run cells that start with = + - @ as formulas. We prefix
    such text with a single quote so it is shown as plain text instead.
    """
    if value is None:
        return ""
    text = str(value)
    if text.startswith(_FORMULA_START):
        return "'" + text
    return text


def _num(value):
    return "" if value is None else value


def invoice_to_csv(invoice: Invoice, validation_status: str) -> str:
    """Return CSV text for one reviewed invoice."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    header = [
        safe_text(invoice.vendor), safe_text(invoice.invoice_number),
        invoice.invoice_date.isoformat() if invoice.invoice_date else "",
        invoice.due_date.isoformat() if invoice.due_date else "",
        safe_text(invoice.currency),
        _num(invoice.subtotal), _num(invoice.tax), _num(invoice.tax_rate),
        _num(invoice.discount), _num(invoice.shipping), _num(invoice.total),
    ]
    items = invoice.line_items or [None]  # still write one row if no items
    for i, item in enumerate(items, 1):
        if item is None:
            line = ["", "", "", "", ""]
        else:
            line = [i, safe_text(item.description), _num(item.quantity),
                    _num(item.unit_price), _num(item.amount)]
        writer.writerow(header + line + [validation_status])
    return out.getvalue()
