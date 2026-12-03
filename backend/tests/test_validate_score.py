from datetime import date

from app.pipeline.score import field_confidence, locate_value, score
from app.pipeline.validate import validate
from app.schemas.extraction import (
    FIELD_NAMES,
    DraftField,
    ExtractionDraft,
    RuleResult,
    SourceToken,
)
from app.schemas.ocr import OcrPage, OcrResult, OcrToken

TODAY = date(2026, 12, 3)
LINES = [
    "TOKO MAJU",
    "12/03/2025 10:15",
    "SUBTOTAL 100.00",
    "PPN 11.00",
    "TOTAL Rp 111.00",
]


def ocr(score: float = 0.9) -> OcrResult:
    tokens = [
        OcrToken(id=i, text=text, bbox=(0, i * 10, 100, i * 10 + 8), score=score)
        for i, text in enumerate(LINES)
    ]
    return OcrResult(engine="fake-ocr", pages=[OcrPage(page_number=1, tokens=tokens)])


def field(value: str | None, *lines: int) -> DraftField:
    sources = [SourceToken(page=1, token_id=i, bbox=(0, i * 10, 100, i * 10 + 8)) for i in lines]
    return DraftField(value=value, sources=sources)


def draft(**overrides: DraftField) -> ExtractionDraft:
    fields = {
        "vendor_name": field("TOKO MAJU", 0),
        "document_date": field("12/03/2025", 1),
        "invoice_number": field(None),
        "currency": field("Rp", 4),
        "subtotal": field("100.00", 2),
        "tax": field("11.00", 3),
        "total": field("Rp 111.00", 4),
    }
    fields.update(overrides)
    return ExtractionDraft(
        document_id="D1",
        ocr_engine="fake-ocr",
        model="fake-llm",
        prompt_version="v",
        fields=fields,
        latency_s=1.0,
        attempts=1,
    )


def rules(report, name: str) -> dict[str, bool]:
    return {r.rule: r.passed for r in report.rules.get(name, [])}


def test_clean_document_passes_and_normalizes() -> None:
    report = validate(draft(), ocr(), TODAY)
    assert report.values == {
        "vendor_name": "TOKO MAJU",
        "document_date": "2025-03-12",
        "invoice_number": None,
        "currency": "IDR",
        "subtotal": "100.00",
        "tax": "11.00",
        "total": "111.00",
    }
    failed = [(n, r.rule) for n, rs in report.rules.items() for r in rs if not r.passed]
    assert failed == []
    assert rules(report, "document_date")["date_format_assumed"]  # 12/03 recorded as dd/mm


def test_missing_required_field_fails() -> None:
    report = validate(draft(vendor_name=field(None)), ocr(), TODAY)
    assert rules(report, "vendor_name") == {"required_present": False}


def test_future_and_unreadable_dates_fail() -> None:
    future = validate(draft(document_date=field("12/03/2027")), ocr(), TODAY)
    assert rules(future, "document_date")["date_valid"] is False
    garbage = validate(draft(document_date=field("TOKO")), ocr(), TODAY)
    assert rules(garbage, "document_date")["date_valid"] is False
    assert garbage.values["document_date"] is None


def test_sum_mismatch_flags_all_three_amounts() -> None:
    report = validate(draft(tax=field("PPN 11.00", 3), total=field("120.00")), ocr(), TODAY)
    for name in ("subtotal", "tax", "total"):
        assert rules(report, name)["total_equals_subtotal_plus_tax"] is False


def test_tax_inclusive_subtotal_passes() -> None:
    report = validate(draft(subtotal=field("TOTAL Rp 111.00", 4)), ocr(), TODAY)
    assert rules(report, "total")["total_equals_subtotal_plus_tax"] is True


def test_non_positive_total_fails() -> None:
    lines = OcrResult(
        engine="x",
        pages=[
            OcrPage(page_number=1, tokens=[OcrToken(id=0, text="TOTAL 0.00", bbox=(0, 0, 1, 1))])
        ],
    )
    report = validate(draft(total=field("0.00", 0)), lines, TODAY)
    assert rules(report, "total")["amount_positive"] is False


def test_unknown_currency_uses_default_and_is_noted() -> None:
    report = validate(draft(currency=field("$")), ocr(), TODAY)
    assert report.values["currency"] == "IDR"
    assert "currency" in report.defaulted
    assert rules(report, "currency") == {"currency_default": True}


def test_value_not_in_ocr_text_is_flagged() -> None:
    report = validate(draft(vendor_name=field("TOKO SEJAHTERA", 0)), ocr(), TODAY)
    assert rules(report, "vendor_name")["value_in_ocr_text"] is False


def test_value_match_ignores_case_and_spacing() -> None:
    report = validate(draft(vendor_name=field("toko  maju", 0)), ocr(), TODAY)
    assert rules(report, "vendor_name")["value_in_ocr_text"] is True


def test_confidence_rules() -> None:
    scores = {(1, 0): 0.8, (1, 1): 0.6}
    both = field("x", 0, 1)
    assert field_confidence(both, [], scores) == 0.7
    failed = [RuleResult(rule="date_valid", passed=False)]
    assert field_confidence(both, failed, scores) == 0.35
    hallucinated = [RuleResult(rule="value_in_ocr_text", passed=False)]
    assert field_confidence(both, hallucinated, scores) == 0.0
    assert field_confidence(field("x"), [], scores) == 0.5  # nothing cited
    assert field_confidence(both, [], scores, defaulted=True) == 0.5


def test_score_builds_output_shape() -> None:
    d = draft(currency=field(None))
    result = score(d, validate(d, ocr(0.9), TODAY), ocr(0.9))
    assert tuple(result.fields) == FIELD_NAMES
    total = result.fields["total"]
    assert (total.value, total.confidence) == ("111.00", 0.9)
    assert total.source is not None
    assert (total.source.page, total.source.token_ids, total.source.bbox) == (
        1,
        [4],
        (0, 40, 100, 48),
    )
    assert result.fields["invoice_number"].confidence is None  # optional, absent
    currency = result.fields["currency"]
    assert (currency.value, currency.confidence, currency.source) == ("IDR", 0.5, None)


def test_required_missing_scores_zero() -> None:
    d = draft(total=field(None))
    result = score(d, validate(d, ocr(), TODAY), ocr())
    assert result.fields["total"].confidence == 0.0


def test_source_box_encloses_all_tokens_on_first_page() -> None:
    d = draft(vendor_name=field("TOKO MAJU 12/03/2025", 0, 1))  # value spans two lines
    source = score(d, validate(d, ocr(), TODAY), ocr()).fields["vendor_name"].source
    assert source is not None
    assert (source.token_ids, source.bbox) == ([0, 1], (0, 0, 100, 18))


def page_ocr(lines: list[tuple[str, tuple[int, int, int, int]]]) -> OcrResult:
    tokens = [OcrToken(id=i, text=t, bbox=b, score=0.9) for i, (t, b) in enumerate(lines)]
    return OcrResult(engine="x", pages=[OcrPage(page_number=1, tokens=tokens)])


def cite(o: OcrResult, *ids: int) -> list[SourceToken]:
    return [SourceToken(page=1, token_id=i, bbox=o.pages[0].tokens[i].bbox) for i in ids]


def test_locate_value_moves_from_label_to_value_on_same_row() -> None:
    o = page_ocr(
        [
            ("Total Sales :", (10, 100, 80, 110)),
            ("327.00", (200, 101, 240, 111)),
            ("CASH :", (10, 120, 60, 130)),
            ("327.00", (200, 121, 240, 131)),
        ]
    )
    found = locate_value(cite(o, 0), ["327.00"], o)
    assert [s.token_id for s in found] == [1]  # same row as the cited label, not the CASH row


def test_locate_value_keeps_cited_tokens_that_contain_value() -> None:
    o = page_ocr([("TOTAL RM 9.00", (0, 0, 50, 10)), ("9.00", (0, 50, 20, 60))])
    assert [s.token_id for s in locate_value(cite(o, 0), ["RM 9.00", "9.00"], o)] == [0]


def test_locate_value_tries_normalized_form_and_falls_back() -> None:
    o = page_ocr([("TOTAL", (0, 0, 30, 10)), ("RM", (40, 0, 50, 10)), ("37.10", (60, 0, 90, 10))])
    found = locate_value(cite(o, 0), ["RM 37.10", "37.10"], o)  # raw is split over two lines
    assert [s.token_id for s in found] == [2]
    assert locate_value(cite(o, 0), ["99.99"], o) == cite(o, 0)  # nothing found: keep cited
    assert locate_value([], ["37.10"], o) == []


def test_score_uses_located_source_for_box_and_confidence() -> None:
    o = page_ocr([("Total :", (10, 100, 50, 110)), ("8.20", (200, 100, 230, 110))])
    o = o.model_copy(
        update={
            "pages": [
                o.pages[0].model_copy(
                    update={
                        "tokens": [
                            o.pages[0].tokens[0].model_copy(update={"score": 0.4}),
                            o.pages[0].tokens[1],
                        ]
                    }
                )
            ]
        }
    )
    d = draft(
        total=DraftField(value="8.20", sources=cite(o, 0)), subtotal=field(None), tax=field(None)
    )
    total = score(d, validate(d, o, TODAY), o).fields["total"]
    assert total.source is not None
    assert total.source.token_ids == [1]
    assert total.confidence == 0.9  # score of the value line, not the label line


def test_registration_number_is_removed_and_noted() -> None:
    o = page_ocr([("99 SPEED MART S/B (519537-X)", (0, 0, 100, 10))])
    d = draft(vendor_name=DraftField(value="99 SPEED MART S/B (519537-X)", sources=cite(o, 0)))
    report = validate(d, o, TODAY)
    assert report.values["vendor_name"] == "99 SPEED MART S/B"
    assert rules(report, "vendor_name")["name_cleaned"] is True
    assert rules(report, "vendor_name")["value_in_ocr_text"] is True  # raw value still checked
