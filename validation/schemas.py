"""Pydantic models: the fixed JSON schema for an invoice.

Every extracted invoice (and every user edit from the browser) is checked
against these models, so the rest of the code can rely on correct types.
"""
import re
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator

_JUNK = re.compile(r"[,\s]|Rs\.?|INR|USD|EUR|GBP|[$€£₹]", re.IGNORECASE)


def _to_number(value):
    """Turn '1,234.50', '₹ 99', '' or None into a float (or None)."""
    if value is None or isinstance(value, bool):
        return None if value is None else value
    if isinstance(value, (int, float)):
        return float(value)
    text = _JUNK.sub("", str(value))
    if text == "":
        return None
    return float(text)  # ValueError -> Pydantic reports a clear error


def _to_text(value):
    """Strip whitespace; empty strings become None."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _to_date(value):
    """Accept None / '' / 'YYYY-MM-DD'. Anything else is an error."""
    if value in (None, ""):
        return None
    if isinstance(value, (date, datetime)):
        return value
    return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()


class LineItem(BaseModel):
    description: Optional[str] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None

    _text = field_validator("description", mode="before")(_to_text)
    _nums = field_validator("quantity", "unit_price", "amount", mode="before")(_to_number)


class Invoice(BaseModel):
    vendor: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    currency: Optional[str] = None
    line_items: List[LineItem] = []
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    total: Optional[float] = None
    # Optional extras that make the tax / total checks more accurate.
    tax_rate: Optional[float] = None      # percent, e.g. 18 for 18 %
    discount: Optional[float] = None      # positive number
    shipping: Optional[float] = None      # extra charge, positive number

    _text = field_validator("vendor", "invoice_number", mode="before")(_to_text)
    _dates = field_validator("invoice_date", "due_date", mode="before")(_to_date)
    _nums = field_validator(
        "subtotal", "tax", "total", "tax_rate", "discount", "shipping", mode="before"
    )(_to_number)

    @field_validator("currency", mode="before")
    @classmethod
    def _currency(cls, value):
        value = _to_text(value)
        if value is None:
            return None
        value = value.upper()
        if not re.fullmatch(r"[A-Z]{3}", value):
            raise ValueError("currency must be a 3-letter code such as INR or USD")
        return value


# Keys of the fixed schema, in a stable order (used by the extractor and tests).
INVOICE_FIELDS = list(Invoice.model_fields.keys())
