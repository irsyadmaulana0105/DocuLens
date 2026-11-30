"""Experiment E1 (Tesseract vs PaddleOCR): data loading, scoring and report rendering.

The runner lives in `eval/run_e1_ocr.py`; this module keeps the testable logic.
Primary metric is case-insensitive corpus CER (SROIE ground truth is all upper case).
Reported alongside: WER and bag-of-words P/R/F1 (order-independent).
Case-sensitive CER is kept in the run JSON only; it is not meaningful for SROIE.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from app.eval.metrics.bag_of_words import bow_count, corpus_bow
from app.eval.metrics.cer_wer import cer, corpus_cer, corpus_wer, wer


@dataclass(frozen=True)
class SubsetDoc:
    key: str
    image_path: Path
    reference: str  # ground-truth lines joined by newline


@dataclass(frozen=True)
class OcrRecord:
    key: str
    engine: str
    reference: str
    hypothesis: str
    latency_s: float


def load_subset(subset_dir: Path) -> list[SubsetDoc]:
    """Docs listed in `manifest.json` of a `scripts/prepare_sroie.py` export, in manifest order."""
    manifest = json.loads((subset_dir / "manifest.json").read_text(encoding="utf-8"))
    docs = []
    for name in manifest["keys"]:
        truth = json.loads((subset_dir / f"{name}.json").read_text(encoding="utf-8"))
        docs.append(
            SubsetDoc(
                key=truth["key"],
                image_path=subset_dir / f"{name}.jpg",
                reference="\n".join(truth["words"]),
            )
        )
    return docs


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank percentile, q in [0, 100]."""
    if not values:
        raise ValueError("percentile of empty list")
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize(records: list[OcrRecord]) -> dict[str, float | int]:
    pairs = [(r.reference, r.hypothesis) for r in records]
    latencies = [r.latency_s for r in records]
    bow = corpus_bow(pairs, ignore_case=True)
    return {
        "n": len(records),
        "cer_ci": corpus_cer(pairs, ignore_case=True),
        "cer_cs": corpus_cer(pairs),
        "wer_ci": corpus_wer(pairs, ignore_case=True),
        "bow_precision_ci": bow.precision,
        "bow_recall_ci": bow.recall,
        "bow_f1_ci": bow.f1,
        "latency_p50_s": percentile(latencies, 50),
        "latency_p95_s": percentile(latencies, 95),
    }


def per_doc_rows(records: list[OcrRecord]) -> list[dict[str, str | float]]:
    return [
        {
            "key": r.key,
            "engine": r.engine,
            "cer_ci": round(cer(r.reference, r.hypothesis, ignore_case=True), 4),
            "cer_cs": round(cer(r.reference, r.hypothesis), 4),
            "wer_ci": round(wer(r.reference, r.hypothesis, ignore_case=True), 4),
            "bow_f1_ci": round(bow_count(r.reference, r.hypothesis, ignore_case=True).f1, 4),
            "latency_s": round(r.latency_s, 3),
        }
        for r in records
    ]


def render_report(run: dict) -> str:
    """Markdown summary for eval/reports/. Error analysis is added by hand afterwards."""
    lines = [
        "# E1 — OCR: Tesseract vs PaddleOCR (subset dev)",
        "",
        "> Bagian Setup dan Hasil dibuat otomatis oleh `eval/run_e1_ocr.py`.",
        "",
        "## Setup",
        f"- Data: `{run['subset']}` (n={run['n_docs']}, split {run['split']}, seed {run['seed']})",
        f"- Git commit: `{run['git_commit']}`",
        f"- Waktu run: {run['created_at']}",
        f"- Perangkat: {run['hardware']}",
        "- Ground truth: teks baris dari anotasi box asli SROIE (ADR-010).",
        "- Metrik utama: CER corpus-level, case-insensitive; Unicode NFKC + whitespace "
        "dinormalisasi.",
        "- BoW P/R/F1: kata dibandingkan sebagai multiset (tanpa urutan) untuk memisahkan "
        "efek urutan baca dari salah baca; kata tergabung tetap dihitung salah.",
        "- CER case-sensitive hanya disimpan di run JSON (GT SROIE seluruhnya huruf kapital).",
        "- Latensi per gambar diukur setelah warm-up (inisialisasi engine dicatat terpisah).",
        "- OCR yang gagal di-retry sekali; dokumen yang tetap gagal tidak ikut CER "
        "(kolom `gagal`).",
        "",
        "## Hasil",
        "",
        "| Engine | n | CER (ci) | WER (ci) | BoW P | BoW R | BoW F1 | p50 (s) | p95 (s) "
        "| init (s) "
        "| retry | gagal |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for engine, m in run["engines"].items():
        lines.append(
            f"| `{engine}` | {m['n']} | {m['cer_ci']:.3f} | {m['wer_ci']:.3f} "
            f"| {m['bow_precision_ci']:.3f} | {m['bow_recall_ci']:.3f} "
            f"| {m['bow_f1_ci']:.3f} | {m['latency_p50_s']:.2f} | {m['latency_p95_s']:.2f} "
            f"| {m['init_s']:.1f} | {m['retries']} | {m['failures']} |"
        )
    lines += [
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
    return "\n".join(lines)
