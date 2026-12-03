"""Validate stage: normalize draft values and run the rules in docs/extraction-schema.md.

`total_equals_items_sum` is not run yet: line items are not extracted (ADR-006).
Rule results are attached to every field they concern, so the reviewer sees why a field is
flagged. Normalization notes (assumed dd/mm order, default currency, removed registration
number) are recorded as passed rules with a reason, as the schema asks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.pipeline.normalize import (
    DEFAULT_CURRENCY,
    clean_text,
    clean_vendor_name,
    parse_amount,
    parse_currency,
    parse_date,
)
from app.schemas.extraction import FIELD_NAMES, ExtractionDraft, RuleResult
from app.schemas.ocr import OcrResult

REQUIRED_FIELDS = ("vendor_name", "document_date", "currency", "total")
AMOUNT_FIELDS = ("subtotal", "tax", "total")
# Absolute tolerance for sum checks: covers 0.05 cash rounding (e.g. Malaysia) and cents.
SUM_TOLERANCE = Decimal("0.05")


@dataclass
class ValidationReport:
    values: dict[str, str | None]  # normalized values
    rules: dict[str, list[RuleResult]] = field(default_factory=dict)
    defaulted: set[str] = field(default_factory=set)  # fields filled by a default, not the doc

    def add(self, names: tuple[str, ...] | str, result: RuleResult) -> None:
        for name in (names,) if isinstance(names, str) else names:
            self.rules.setdefault(name, []).append(result)


def _compact(text: str) -> str:
    return "".join(text.casefold().split())


def _normalize(draft: ExtractionDraft, report: ValidationReport) -> dict[str, Decimal | None]:
    amounts: dict[str, Decimal | None] = {}
    for name in FIELD_NAMES:
        raw = draft.fields[name].value
        if name == "document_date":
            parsed = parse_date(raw)
            report.values[name] = parsed.value.isoformat() if parsed else None
            if parsed and parsed.ambiguous:
                reason = f"'{raw}' is ambiguous; read as day/month"
                report.add(name, RuleResult(rule="date_format_assumed", passed=True, reason=reason))
        elif name in AMOUNT_FIELDS:
            amounts[name] = parse_amount(raw)
            report.values[name] = str(amounts[name]) if amounts[name] is not None else None
            if raw and amounts[name] is None:
                reason = f"cannot read an amount from '{raw}'"
                report.add(name, RuleResult(rule="amount_parseable", passed=False, reason=reason))
        elif name == "currency":
            code = parse_currency(raw)
            if code is None:
                code = DEFAULT_CURRENCY
                report.defaulted.add(name)
                reason = f"'{raw}' not recognized" if raw else "no currency printed"
                reason += f"; default {DEFAULT_CURRENCY} used"
                report.add(name, RuleResult(rule="currency_default", passed=True, reason=reason))
            report.values[name] = code
        elif name == "vendor_name":
            report.values[name], removed = clean_vendor_name(raw)
            if removed:
                reason = f"registration number removed from '{raw}'"
                report.add(name, RuleResult(rule="name_cleaned", passed=True, reason=reason))
        else:
            report.values[name] = clean_text(raw)
    return amounts


def _check_required(draft: ExtractionDraft, report: ValidationReport) -> None:
    for name in REQUIRED_FIELDS:
        if name in report.defaulted:
            continue
        present = report.values[name] is not None or bool(draft.fields[name].value)
        reason = None if present else "required field is empty"
        report.add(name, RuleResult(rule="required_present", passed=present, reason=reason))


def _check_date(draft: ExtractionDraft, report: ValidationReport, today: date) -> None:
    raw, value = draft.fields["document_date"].value, report.values["document_date"]
    if raw is None:
        return
    if value is None:
        result = RuleResult(rule="date_valid", passed=False, reason=f"cannot read a date: '{raw}'")
    elif date.fromisoformat(value) > today:
        result = RuleResult(rule="date_valid", passed=False, reason=f"{value} is in the future")
    else:
        result = RuleResult(rule="date_valid", passed=True)
    report.add("document_date", result)


def _check_amounts(amounts: dict[str, Decimal | None], report: ValidationReport) -> None:
    total, subtotal, tax = amounts["total"], amounts["subtotal"], amounts["tax"]
    if total is not None:
        positive = total > 0
        reason = None if positive else f"total {total} is not positive"
        report.add("total", RuleResult(rule="amount_positive", passed=positive, reason=reason))
    if None in (total, subtotal, tax):
        return
    assert total is not None and subtotal is not None and tax is not None
    if abs(subtotal + tax - total) <= SUM_TOLERANCE:
        result = RuleResult(rule="total_equals_subtotal_plus_tax", passed=True)
    elif abs(subtotal - total) <= SUM_TOLERANCE:  # many receipts print a tax-inclusive subtotal
        reason = "subtotal already includes tax"
        result = RuleResult(rule="total_equals_subtotal_plus_tax", passed=True, reason=reason)
    else:
        reason = f"subtotal {subtotal} + tax {tax} = {subtotal + tax} != total {total}"
        result = RuleResult(rule="total_equals_subtotal_plus_tax", passed=False, reason=reason)
    report.add(("subtotal", "tax", "total"), result)


def _check_in_ocr(draft: ExtractionDraft, ocr: OcrResult, report: ValidationReport) -> None:
    """Anti-hallucination: the raw value must appear in the OCR text (case/spacing ignored)."""
    document = _compact(ocr.full_text())
    for name in FIELD_NAMES:
        raw = draft.fields[name].value
        if raw is None or name in report.defaulted:
            continue
        found = _compact(raw) in document
        reason = None if found else f"'{raw}' does not appear in the OCR text"
        report.add(name, RuleResult(rule="value_in_ocr_text", passed=found, reason=reason))


def validate(draft: ExtractionDraft, ocr: OcrResult, today: date | None = None) -> ValidationReport:
    report = ValidationReport(values={})
    amounts = _normalize(draft, report)
    _check_required(draft, report)
    _check_date(draft, report, today or date.today())
    _check_amounts(amounts, report)
    _check_in_ocr(draft, ocr, report)
    return report
