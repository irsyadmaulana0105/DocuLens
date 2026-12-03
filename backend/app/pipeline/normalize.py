"""Normalize raw extracted values (docs/extraction-schema.md, "Aturan Normalisasi").

The LLM copies values exactly as printed; these functions turn them into the stored forms:
ISO dates, decimal strings without separators or symbols, ISO 4217 currency codes.
They return None when a value cannot be parsed; they never guess silently.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

DEFAULT_CURRENCY = "IDR"  # extraction-schema: default when the document gives no hint

_MONTHS = {
    "jan": 1, "january": 1, "januari": 1,
    "feb": 2, "february": 2, "februari": 2,
    "mar": 3, "march": 3, "maret": 3,
    "apr": 4, "april": 4,
    "may": 5, "mei": 5,
    "jun": 6, "june": 6, "juni": 6,
    "jul": 7, "july": 7, "juli": 7,
    "aug": 8, "august": 8, "agu": 8, "ags": 8, "agustus": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "okt": 10, "oktober": 10,
    "nov": 11, "november": 11, "nopember": 11,
    "dec": 12, "december": 12, "des": 12, "desember": 12,
}  # fmt: skip

_YMD = re.compile(r"\b(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})\b")
_DMY = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2}|\d{4})\b")
_D_MON_Y = re.compile(r"\b(\d{1,2})[\s\-/.]*([A-Za-z]{3,9})\.?[\s\-/.,]*(\d{4}|\d{2})\b")
_MON_D_Y = re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b")

_NUMBER = re.compile(r"\d[\d.,]*\d|\d")

_CURRENCY_ALIASES = {
    "rm": "MYR", "myr": "MYR",
    "rp": "IDR", "rp.": "IDR", "idr": "IDR",
    "s$": "SGD", "sgd": "SGD",
    "us$": "USD", "usd": "USD",
    "eur": "EUR", "€": "EUR",
}  # fmt: skip


@dataclass(frozen=True)
class ParsedDate:
    value: date
    ambiguous: bool  # day and month could be swapped (both <= 12); dd/mm was assumed


def _year(text: str) -> int:
    year = int(text)
    return 2000 + year if len(text) == 2 else year


def _make_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_date(raw: str | None) -> ParsedDate | None:
    """First date found in `raw`. Numeric day/month order is assumed dd/mm (Indonesian use)."""
    if not raw:
        return None
    if m := _YMD.search(raw):
        d = _make_date(int(m[1]), int(m[2]), int(m[3]))
        return ParsedDate(d, ambiguous=False) if d else None
    if m := _DMY.search(raw):
        day, month = int(m[1]), int(m[2])
        d = _make_date(_year(m[3]), month, day)
        return ParsedDate(d, ambiguous=day <= 12 and month <= 12 and day != month) if d else None
    if (m := _D_MON_Y.search(raw)) and m[2].lower() in _MONTHS:
        d = _make_date(_year(m[3]), _MONTHS[m[2].lower()], int(m[1]))
        return ParsedDate(d, ambiguous=False) if d else None
    if (m := _MON_D_Y.search(raw)) and m[1].lower() in _MONTHS:
        d = _make_date(int(m[3]), _MONTHS[m[1].lower()], int(m[2]))
        return ParsedDate(d, ambiguous=False) if d else None
    return None


def _number_to_decimal(token: str) -> Decimal | None:
    """'1,234.50' / '1.234,50' / '125.000' / '8.20' -> Decimal."""
    has_dot, has_comma = "." in token, "," in token
    if has_dot and has_comma:
        decimal_sep = "." if token.rfind(".") > token.rfind(",") else ","
        thousands = "," if decimal_sep == "." else "."
        token = token.replace(thousands, "").replace(decimal_sep, ".")
    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        parts = token.split(sep)
        if len(parts) > 2 or len(parts[-1]) == 3:  # 1.250.000 or 125.000 -> thousands
            token = token.replace(sep, "")
        else:
            token = token.replace(sep, ".")
    try:
        return Decimal(token)
    except InvalidOperation:
        return None


def parse_amount(raw: str | None) -> Decimal | None:
    """Last number in `raw` (labels like 'GST @6%: $0.46' keep only 0.46), rounded to cents."""
    if not raw:
        return None
    numbers = _NUMBER.findall(raw)
    if not numbers:
        return None
    value = _number_to_decimal(numbers[-1])
    return value.quantize(Decimal("0.01")) if value is not None else None


def parse_currency(raw: str | None) -> str | None:
    """ISO 4217 code for a printed symbol/code, or None when unknown or ambiguous (e.g. '$')."""
    if not raw:
        return None
    return _CURRENCY_ALIASES.get(raw.strip().lower())


# Company registration number in brackets, e.g. "(519537-X)", "(139386 X)", "(JM0352019-K)".
# Needs 5+ digits, so "(M)", "(KL)" and "(SEMENYIH)" are kept.
_REGISTRATION_NO = re.compile(r"\s*\(\s*[A-Za-z]{0,3}\d{5,}(?:[\s-]*[A-Za-z])?\s*\)")


def clean_vendor_name(raw: str | None) -> tuple[str | None, bool]:
    """Trimmed name without bracketed registration numbers; True when one was removed."""
    text = clean_text(raw)
    if text is None:
        return None, False
    cleaned = clean_text(_REGISTRATION_NO.sub(" ", text))
    if cleaned is None:  # the whole name was a number: keep it for the reviewer
        return text, False
    return cleaned, cleaned != text


def clean_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = " ".join(raw.split())
    return text or None
