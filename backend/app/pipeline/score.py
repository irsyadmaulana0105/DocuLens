"""Score stage: initial per-field confidence (FR-24, docs/architecture.md §4).

confidence = mean OCR score of the field's source tokens
             x FAILED_RULE_FACTOR for every failed rule
             = 0 when the value does not appear in the OCR text (likely hallucinated)

The weights are a first guess, not calibrated; calibration is experiment E3. Do not call
these scores "calibrated" before E3 has measured them.
"""

from __future__ import annotations

from statistics import fmean

from app.pipeline.validate import REQUIRED_FIELDS, ValidationReport
from app.schemas.extraction import (
    FIELD_NAMES,
    DraftField,
    ExtractionDraft,
    FieldSource,
    RuleResult,
    ValidatedExtraction,
    ValidatedField,
)
from app.schemas.ocr import OcrResult

FAILED_RULE_FACTOR = 0.5
UNKNOWN_SOURCE_SCORE = 0.5  # no cited tokens, no OCR score, or a default value


def _token_scores(ocr: OcrResult) -> dict[tuple[int, int], float | None]:
    return {(p.page_number, t.id): t.score for p in ocr.pages for t in p.tokens}


def _source(draft_field: DraftField) -> FieldSource | None:
    """Tokens on the first cited page and the box that encloses them."""
    if not draft_field.sources:
        return None
    page = draft_field.sources[0].page
    tokens = [s for s in draft_field.sources if s.page == page]
    bbox = (
        min(s.bbox[0] for s in tokens),
        min(s.bbox[1] for s in tokens),
        max(s.bbox[2] for s in tokens),
        max(s.bbox[3] for s in tokens),
    )
    return FieldSource(page=page, token_ids=[s.token_id for s in tokens], bbox=bbox)


def field_confidence(
    draft_field: DraftField,
    rules: list[RuleResult],
    token_scores: dict[tuple[int, int], float | None],
    defaulted: bool = False,
) -> float:
    if any(r.rule == "value_in_ocr_text" and not r.passed for r in rules):
        return 0.0
    scores = [token_scores.get((s.page, s.token_id)) for s in draft_field.sources]
    known = [s for s in scores if s is not None]
    base = fmean(known) if known and not defaulted else UNKNOWN_SOURCE_SCORE
    failed = sum(1 for r in rules if not r.passed)
    return round(base * FAILED_RULE_FACTOR**failed, 4)


def score(draft: ExtractionDraft, report: ValidationReport, ocr: OcrResult) -> ValidatedExtraction:
    token_scores = _token_scores(ocr)
    fields: dict[str, ValidatedField] = {}
    for name in FIELD_NAMES:
        draft_field, rules = draft.fields[name], report.rules.get(name, [])
        value = report.values[name]
        defaulted = name in report.defaulted
        if value is None and draft_field.value is None and name not in REQUIRED_FIELDS:
            confidence = None  # optional and absent: nothing to review
        elif value is None:
            confidence = 0.0  # required but missing, or present but unreadable
        else:
            confidence = field_confidence(draft_field, rules, token_scores, defaulted)
        fields[name] = ValidatedField(
            value=value,
            confidence=confidence,
            source=None if defaulted else _source(draft_field),
            validation=rules,
        )
    return ValidatedExtraction(
        document_id=draft.document_id,
        fields=fields,
        ocr_engine=draft.ocr_engine,
        model=draft.model,
        prompt_version=draft.prompt_version,
    )
