"""Experiment E2 (field extraction, OCR + LLM): ground truth, scoring and report rendering.

The runner lives in `eval/run_e2_extraction.py`; this module keeps the testable logic.
Scored fields for SROIE: vendor_name, document_date, total (ADR-008).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean

from app.eval.e1 import percentile
from app.eval.metrics.field_f1 import SROIE_FIELDS, FieldCount, score_field, total_count
from app.schemas.extraction import ValidatedExtraction


@dataclass(frozen=True)
class FieldRecord:
    key: str
    field: str
    predicted: str | None  # normalized pipeline value
    expected: str | None  # raw ground truth
    count: FieldCount
    confidence: float | None
    failed_rules: tuple[str, ...]

    @property
    def correct(self) -> bool:
        return self.count.exact == 1


@dataclass(frozen=True)
class DocRun:
    key: str
    latency_s: float
    input_tokens: int | None
    output_tokens: int | None
    cached: bool


def load_truth(subset_dir: Path) -> dict[str, dict[str, str | None]]:
    """SROIE entities per document key, mapped to pipeline field names."""
    manifest = json.loads((subset_dir / "manifest.json").read_text(encoding="utf-8"))
    truth = {}
    for key in manifest["keys"]:
        entities = json.loads((subset_dir / f"{key}.json").read_text(encoding="utf-8"))["entities"]
        truth[key] = {name: entities.get(sroie) for name, sroie in SROIE_FIELDS.items()}
    return truth


def field_records(
    result: ValidatedExtraction | None, key: str, expected: dict[str, str | None]
) -> list[FieldRecord]:
    """One record per scored field; a failed extraction (None) predicts nothing."""
    records = []
    for name in SROIE_FIELDS:
        field = result.fields[name] if result else None
        predicted = field.value if field else None
        records.append(
            FieldRecord(
                key=key,
                field=name,
                predicted=predicted,
                expected=expected.get(name),
                count=score_field(name, predicted, expected.get(name)),
                confidence=field.confidence if field else None,
                failed_rules=tuple(r.rule for r in field.validation if not r.passed)
                if field
                else (),
            )
        )
    return records


def _metrics(count: FieldCount) -> dict[str, float | int]:
    return {
        "n": count.n,
        "precision": count.precision,
        "recall": count.recall,
        "f1": count.f1,
        "exact_match": count.exact_match,
    }


def _mean_confidence(records: list[FieldRecord], correct: bool) -> float | None:
    values = [r.confidence for r in records if r.correct is correct and r.confidence is not None]
    return fmean(values) if values else None


def _mean(values: list[int | None]) -> float | None:
    known = [v for v in values if v is not None]
    return fmean(known) if known else None


def summarize(records: list[FieldRecord], docs: list[DocRun]) -> dict:
    per_field = {
        name: _metrics(total_count(r.count for r in records if r.field == name))
        for name in SROIE_FIELDS
    }
    fresh = [d.latency_s for d in docs if not d.cached]
    latencies = fresh or [d.latency_s for d in docs]
    return {
        "fields": per_field,
        "micro": _metrics(total_count(r.count for r in records)),
        "n_docs": len(docs),
        "latency_p50_s": percentile(latencies, 50) if latencies else None,
        "latency_p95_s": percentile(latencies, 95) if latencies else None,
        "latency_from_cache": not fresh,
        "mean_input_tokens": _mean([d.input_tokens for d in docs]),
        "mean_output_tokens": _mean([d.output_tokens for d in docs]),
        "mean_confidence_correct": _mean_confidence(records, True),
        "mean_confidence_wrong": _mean_confidence(records, False),
    }


def record_rows(records: list[FieldRecord]) -> list[dict[str, str | float | int | None]]:
    """Per-field rows for the CSV; also the input for confidence calibration (E3)."""
    return [
        {
            "key": r.key,
            "field": r.field,
            "predicted": r.predicted,
            "expected": r.expected,
            "correct": int(r.correct),
            "confidence": r.confidence,
            "failed_rules": ";".join(r.failed_rules),
        }
        for r in records
    ]


def _fmt(value: float | None, digits: int = 3) -> str:
    return "–" if value is None else f"{value:.{digits}f}"


def render_report(run: dict) -> str:
    s = run["summary"]
    rows = [
        f"| `{name}` | {m['n']} | {_fmt(m['precision'])} | {_fmt(m['recall'])} | "
        f"{_fmt(m['f1'])} | {_fmt(m['exact_match'])} |"
        for name, m in [*s["fields"].items(), ("micro (semua field)", s["micro"])]
    ]
    latency_note = " (dari cache run sebelumnya)" if s["latency_from_cache"] else ""
    failures = ", ".join(run["failed_keys"]) or "tidak ada"
    return "\n".join(
        [
            "# E2 — Ekstraksi field: OCR + LLM (subset dev)",
            "",
            "> Bagian Setup dan Hasil dibuat otomatis oleh `eval/run_e2_extraction.py`.",
            "",
            "## Setup",
            f"- Data: `{run['subset']}` (n={run['n_docs']}, split {run['split']}, "
            f"seed {run['seed']})",
            f"- Git commit: `{run['git_commit']}`",
            f"- Waktu run: {run['created_at']}",
            f"- Perangkat: {run['hardware']}",
            f"- OCR: `{run['ocr_engine']}` (hasil cache E1)",
            f"- LLM: `{run['model']}`, prompt `{run['prompt_version']}`, temperature 0, seed 42",
            "- Field dinilai: `vendor_name`↔`company`, `document_date`↔`date`, `total`↔`total` "
            "(currency dikecualikan, ADR-008).",
            "- Normalisasi sebelum dibandingkan: tanggal → ISO, angka → desimal 2 digit, teks → "
            "NFKC + huruf kecil + tanpa spasi.",
            "- Nilai salah dihitung sebagai FP sekaligus FN. Exact match = proporsi dokumen "
            "dengan nilai sama (keduanya kosong dihitung sama).",
            "",
            "## Hasil",
            "",
            "| Field | n | Precision | Recall | F1 | Exact match |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
            f"- Ekstraksi gagal: {len(run['failed_keys'])} ({failures})",
            f"- Latensi LLM per dokumen{latency_note}: p50 {_fmt(s['latency_p50_s'], 1)} s, "
            f"p95 {_fmt(s['latency_p95_s'], 1)} s",
            f"- Token rata-rata: input {_fmt(s['mean_input_tokens'], 0)}, "
            f"output {_fmt(s['mean_output_tokens'], 0)}",
            f"- Confidence rata-rata (belum dikalibrasi): field benar "
            f"{_fmt(s['mean_confidence_correct'])}, field salah {_fmt(s['mean_confidence_wrong'])}",
            "",
            "## Analisis error",
            "",
            "_Belum diisi (minimal 5 contoh kegagalan, lihat docs/evaluation-plan.md §6)._",
            "",
            "## Kesimpulan dan keterbatasan",
            "",
            "_Belum diisi._",
            "",
        ]
    )
