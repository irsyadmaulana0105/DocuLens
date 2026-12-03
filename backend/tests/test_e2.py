import json
from pathlib import Path

import pytest

from app.eval.e2 import DocRun, field_records, load_truth, record_rows, render_report, summarize
from app.schemas.extraction import RuleResult, ValidatedExtraction, ValidatedField


def result(vendor: str | None, date: str | None, total: str | None) -> ValidatedExtraction:
    def f(value: str | None, conf: float | None, rules: list[RuleResult] | None = None):
        return ValidatedField(value=value, confidence=conf, validation=rules or [])

    failed = [RuleResult(rule="value_in_ocr_text", passed=False)]
    return ValidatedExtraction(
        document_id="D",
        fields={
            "vendor_name": f(vendor, 0.9),
            "document_date": f(date, 0.8),
            "invoice_number": f(None, None),
            "currency": f("IDR", 0.5),
            "subtotal": f(None, None),
            "tax": f(None, None),
            "total": f(total, 0.0, failed),
        },
        ocr_engine="ocr",
        model="llm",
        prompt_version="v",
    )


TRUTH = {"vendor_name": "TOKO MAJU", "document_date": "05 MAR 2018", "total": "$8.20"}


def test_load_truth_maps_sroie_keys(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text(json.dumps({"keys": ["K1"]}))
    entities = {"company": "TOKO", "date": "05/03/2018", "address": "x", "total": "1.00"}
    (tmp_path / "K1.json").write_text(json.dumps({"key": "K1", "entities": entities}))
    assert load_truth(tmp_path) == {
        "K1": {"vendor_name": "TOKO", "document_date": "05/03/2018", "total": "1.00"}
    }


def test_field_records_score_and_keep_confidence() -> None:
    records = field_records(result("Toko Maju", "2018-03-05", "9.00"), "K1", TRUTH)
    by_field = {r.field: r for r in records}
    assert [r.field for r in records] == ["vendor_name", "document_date", "total"]
    assert by_field["vendor_name"].correct and by_field["document_date"].correct
    total = by_field["total"]
    assert not total.correct
    assert (total.confidence, total.failed_rules) == (0.0, ("value_in_ocr_text",))


def test_failed_extraction_predicts_nothing() -> None:
    records = field_records(None, "K1", TRUTH)
    assert all(r.predicted is None and r.count.fn == 1 for r in records)


def test_summarize_and_report() -> None:
    records = field_records(result("TOKO MAJU", "2018-03-05", "8.20"), "K1", TRUTH)
    records += field_records(result("OTHER", None, "8.20"), "K2", TRUTH)
    docs = [DocRun("K1", 10.0, 800, 200, cached=False), DocRun("K2", 30.0, None, None, True)]
    s = summarize(records, docs)
    assert s["fields"]["total"]["f1"] == 1.0
    assert s["fields"]["document_date"]["recall"] == 0.5
    assert s["fields"]["vendor_name"]["exact_match"] == 0.5
    assert s["micro"]["n"] == 6
    assert s["latency_p50_s"] == 10.0  # cached runs are left out of latency
    assert s["mean_input_tokens"] == 800
    assert s["mean_confidence_wrong"] == pytest.approx(0.85)  # K2 vendor 0.9 + missing date 0.8

    rows = record_rows(records)
    assert rows[0] == {
        "key": "K1",
        "field": "vendor_name",
        "predicted": "TOKO MAJU",
        "expected": "TOKO MAJU",
        "correct": 1,
        "confidence": 0.9,
        "failed_rules": "",
    }
    run = {
        "subset": "data/x",
        "n_docs": 2,
        "split": "train",
        "seed": 42,
        "git_commit": "abc",
        "created_at": "t",
        "hardware": "h",
        "ocr_engine": "ocr",
        "model": "llm",
        "prompt_version": "v",
        "failed_keys": [],
        "summary": s,
    }
    report = render_report(run)
    assert "| `total` | 2 | 1.000 | 1.000 | 1.000 | 1.000 |" in report
    assert "## Analisis error" in report
