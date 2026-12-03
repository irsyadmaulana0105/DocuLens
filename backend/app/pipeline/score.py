"""Score stage: initial per-field confidence (FR-24, docs/architecture.md §4).

confidence = mean OCR score of the field's source tokens
             x FAILED_RULE_FACTOR for every failed rule
             = 0 when the value does not appear in the OCR text (likely hallucinated)

The weights are a first guess, not calibrated; calibration is experiment E3. Do not call
these scores "calibrated" before E3 has measured them.

Source tokens: the LLM sometimes cites the label line ("Total Sales :") instead of the line
holding the value ("327.00"), which OCR often reads as a separate line. `locate_value` moves
the source to the OCR line that contains the value, nearest to the cited lines, so the UI
highlights the value itself (FR-31).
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
    SourceToken,
    ValidatedExtraction,
    ValidatedField,
)
from app.schemas.ocr import OcrResult

FAILED_RULE_FACTOR = 0.5
UNKNOWN_SOURCE_SCORE = 0.5  # no cited tokens, no OCR score, or a default value


def _token_scores(ocr: OcrResult) -> dict[tuple[int, int], float | None]:
    return {(p.page_number, t.id): t.score for p in ocr.pages for t in p.tokens}


def _compact(text: str) -> str:
    return "".join(text.casefold().split())


def _distance(a: SourceToken, cited: list[SourceToken]) -> float:
    """Vertical distance between box centres, to the nearest cited token (same row = 0)."""
    centre = (a.bbox[1] + a.bbox[3]) / 2
    return min(abs(centre - (c.bbox[1] + c.bbox[3]) / 2) for c in cited)


def locate_value(cited: list[SourceToken], needles: list[str], ocr: OcrResult) -> list[SourceToken]:
    """Source tokens that actually contain the value; falls back to the cited tokens.

    `needles` are forms of the value to look for (raw text, normalized amount), tried in order.
    """
    keys = [k for k in (_compact(n) for n in needles if n) if k]
    if not cited or not keys:
        return cited
    for key in keys:
        hits = [c for c in cited if key in _compact(_text(ocr, c))]
        if hits:
            return hits
    page = cited[0].page
    page_tokens = next((p.tokens for p in ocr.pages if p.page_number == page), [])
    for key in keys:
        candidates = [
            SourceToken(page=page, token_id=t.id, bbox=t.bbox)
            for t in page_tokens
            if key in _compact(t.text)
        ]
        if candidates:
            return [min(candidates, key=lambda c: _distance(c, cited))]
    return cited


def _text(ocr: OcrResult, source: SourceToken) -> str:
    for page in ocr.pages:
        if page.page_number == source.page:
            for token in page.tokens:
                if token.id == source.token_id:
                    return token.text
    return ""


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
        if not defaulted and draft_field.value is not None:
            sources = locate_value(draft_field.sources, [draft_field.value, value or ""], ocr)
            draft_field = draft_field.model_copy(update={"sources": sources})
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
