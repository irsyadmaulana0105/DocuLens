import json
from pathlib import Path

import pytest

from app.eval.e1 import OcrRecord, load_subset, per_doc_rows, percentile, render_report, summarize


def write_subset(tmp_path: Path) -> Path:
    for name, key, words in [("A_1", "A/1", ["SHOP", "TOTAL 9.00"]), ("B", "B", ["X"])]:
        (tmp_path / f"{name}.json").write_text(json.dumps({"key": key, "words": words}))
        (tmp_path / f"{name}.jpg").write_bytes(b"img")
    manifest = {"split": "train", "seed": 42, "n": 2, "keys": ["A_1", "B"]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    return tmp_path


def test_load_subset_follows_manifest(tmp_path: Path) -> None:
    docs = load_subset(write_subset(tmp_path))
    assert [d.key for d in docs] == ["A/1", "B"]
    assert docs[0].reference == "SHOP\nTOTAL 9.00"
    assert docs[0].image_path == tmp_path / "A_1.jpg"


@pytest.mark.parametrize(("q", "expected"), [(0, 1.0), (50, 2.0), (95, 4.0), (100, 4.0)])
def test_percentile_nearest_rank(q: float, expected: float) -> None:
    assert percentile([4.0, 1.0, 3.0, 2.0], q) == expected


def test_percentile_empty_raises() -> None:
    with pytest.raises(ValueError):
        percentile([], 50)


def records() -> list[OcrRecord]:
    return [
        OcrRecord("a", "e", "SHOP A", "shop a", 1.0),
        OcrRecord("b", "e", "TOTAL", "TOTAI", 3.0),
    ]


def test_summarize() -> None:
    m = summarize(records())
    assert m["n"] == 2
    assert m["cer_ci"] == pytest.approx(1 / 11)  # 1 edit over 6 + 5 chars
    assert m["cer_cs"] == pytest.approx(6 / 11)  # 5 case edits + 1 substitution
    assert m["cer_ci_order_free"] == pytest.approx(1 / 11)
    assert m["wer_ci"] == pytest.approx(1 / 3)
    assert (m["latency_p50_s"], m["latency_p95_s"]) == (1.0, 3.0)


def test_per_doc_rows() -> None:
    rows = per_doc_rows(records())
    assert rows[1] == {
        "key": "b",
        "engine": "e",
        "cer_ci": 0.2,
        "cer_ci_order_free": 0.2,
        "cer_cs": 0.2,
        "wer_ci": 1.0,
        "latency_s": 3.0,
    }


def test_render_report_contains_table_row() -> None:
    run = {
        "subset": "data/processed/sroie_dev",
        "n_docs": 2,
        "split": "train",
        "seed": 42,
        "git_commit": "abc123",
        "created_at": "2026-11-30T12:00:00",
        "hardware": "test",
        "engines": {"e": {**summarize(records()), "init_s": 2.5, "retries": 1, "failures": 0}},
    }
    report = render_report(run)
    assert "| `e` | 2 | 0.091 | 0.091 | 0.333 | 1.00 | 3.00 | 2.5 | 1 | 0 |" in report
    assert "abc123" in report
