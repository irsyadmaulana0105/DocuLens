"""Field-level precision/recall/F1 and exact match for extraction (evaluation-plan §3).

Both sides are normalized with the same functions the pipeline uses before comparison:
dates -> ISO, amounts -> 2-decimal Decimal, text -> NFKC + casefold with all whitespace
removed (SROIE ground truth is upper case and OCR spacing varies).

Counting per field and document:
- prediction and truth present, equal   -> TP
- prediction and truth present, unequal -> FP and FN (a wrong value is both)
- prediction only                       -> FP
- truth only                            -> FN
- neither                               -> nothing (still counts as an exact match)
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from app.pipeline.normalize import parse_amount, parse_date

# Pipeline field -> SROIE entity key. currency is excluded for SROIE (ADR-008).
SROIE_FIELDS = {"vendor_name": "company", "document_date": "date", "total": "total"}
DATE_FIELDS = frozenset({"document_date"})
AMOUNT_FIELDS = frozenset({"subtotal", "tax", "total"})


def _text_key(value: str) -> str:
    return "".join(unicodedata.normalize("NFKC", value).casefold().split())


def match_key(field: str, value: str | None) -> str | None:
    """Comparable form of a value; None when empty. Unparseable dates/amounts fall back to text."""
    if value is None or not value.strip():
        return None
    if field in DATE_FIELDS and (parsed := parse_date(value)) is not None:
        return parsed.value.isoformat()
    if field in AMOUNT_FIELDS and (amount := parse_amount(value)) is not None:
        return str(amount)
    return _text_key(value)


@dataclass(frozen=True)
class FieldCount:
    tp: int = 0
    fp: int = 0
    fn: int = 0
    exact: int = 0  # documents where prediction and truth agree (both empty counts)
    n: int = 0  # documents scored

    def __add__(self, other: FieldCount) -> FieldCount:
        return FieldCount(
            self.tp + other.tp,
            self.fp + other.fp,
            self.fn + other.fn,
            self.exact + other.exact,
            self.n + other.n,
        )

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    @property
    def exact_match(self) -> float:
        return self.exact / self.n if self.n else 0.0


def score_field(field: str, predicted: str | None, expected: str | None) -> FieldCount:
    pred, gold = match_key(field, predicted), match_key(field, expected)
    if pred is None and gold is None:
        return FieldCount(exact=1, n=1)
    if pred is not None and pred == gold:
        return FieldCount(tp=1, exact=1, n=1)
    return FieldCount(fp=int(pred is not None), fn=int(gold is not None), n=1)


def total_count(counts: Iterable[FieldCount]) -> FieldCount:
    result = FieldCount()
    for count in counts:
        result += count
    return result
