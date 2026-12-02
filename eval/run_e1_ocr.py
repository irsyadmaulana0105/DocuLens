"""E1: compare OCR engines (Tesseract vs PaddleOCR) on a prepared SROIE subset.

Example (from repo root, backend venv active, `pip install -e "backend[ocr]"`):
    python eval/run_e1_ocr.py --subset data/processed/sroie_dev

Outputs:
    eval/outputs/e1/<engine>/<key>.json   cached OcrResult + latency (gitignored)
    eval/outputs/e1/run_<timestamp>.json  config + metrics (gitignored)
    eval/outputs/e1/per_doc_<timestamp>.csv
    eval/reports/e1_ocr_dev.md            summary table (committed)

Cached OCR results are reused unless --no-cache is given, so metrics can be recomputed
without re-running OCR. Latency comes from the run that produced the cache entry.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import platform
import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.eval.e1 import OcrRecord, load_subset, per_doc_rows, render_report, summarize
from app.pipeline.ocr import OcrEngine
from app.schemas.ocr import OcrResult

REPO_ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("e1")


def make_tesseract() -> OcrEngine:
    from app.pipeline.ocr.tesseract import TesseractEngine

    return TesseractEngine()


def make_paddleocr() -> OcrEngine:
    from app.pipeline.ocr.paddle import PaddleOcrEngine

    return PaddleOcrEngine()


def make_paddleocr_fast() -> OcrEngine:
    from app.pipeline.ocr.paddle import FAST_DET_MODEL, FAST_REC_MODEL, PaddleOcrEngine

    return PaddleOcrEngine(det_model=FAST_DET_MODEL, rec_model=FAST_REC_MODEL)


ENGINES: dict[str, Callable[[], OcrEngine]] = {
    "tesseract": make_tesseract,
    "paddleocr": make_paddleocr,
    "paddleocr-fast": make_paddleocr_fast,
}


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", text)


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        ).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError) as exc:
        log.warning("could not read git commit: %s", exc)
        return "unknown"


MAX_ATTEMPTS = 2  # one retry (PaddleOCR fails sporadically on large scans, ADR-009)


@dataclass
class EngineRun:
    name: str
    init_s: float
    records: list[OcrRecord] = field(default_factory=list)
    retries: int = 0
    failed_keys: list[str] = field(default_factory=list)


def ocr_with_retry(engine: OcrEngine, image: bytes, key: str, run: EngineRun) -> OcrResult | None:
    """Run OCR, retrying once. Returns None (and records the key) if every attempt fails."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return engine.run(image)
        except Exception:
            log.exception(
                "OCR failed: document_id=%s engine=%s attempt=%d/%d",
                key,
                engine.name,
                attempt,
                MAX_ATTEMPTS,
            )
            if attempt < MAX_ATTEMPTS:
                run.retries += 1
    run.failed_keys.append(key)
    return None


def run_engine(label: str, docs: list, cache_root: Path, use_cache: bool) -> EngineRun:
    t0 = time.perf_counter()
    engine = ENGINES[label]()
    run = EngineRun(name=engine.name, init_s=time.perf_counter() - t0)
    cache_dir = cache_root / safe_name(engine.name)
    cache_dir.mkdir(parents=True, exist_ok=True)
    log.info("%s ready in %.1fs (cache: %s)", engine.name, run.init_s, cache_dir)

    warmed = False
    for i, doc in enumerate(docs, start=1):
        cache_file = cache_dir / f"{safe_name(doc.key)}.json"
        if use_cache and cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            result = OcrResult.model_validate(cached["result"])
            latency = cached["latency_s"]
        else:
            image = doc.image_path.read_bytes()
            if not warmed:  # first call is much slower; keep it out of the latency numbers
                warmed = (
                    ocr_with_retry(engine, image, f"{doc.key}#warmup", EngineRun("", 0)) is not None
                )
            t = time.perf_counter()
            result = ocr_with_retry(engine, image, doc.key, run)
            if result is None:
                continue
            latency = time.perf_counter() - t
            cache_file.write_text(
                json.dumps({"latency_s": latency, "result": result.model_dump(mode="json")}),
                encoding="utf-8",
            )
        run.records.append(
            OcrRecord(doc.key, engine.name, doc.reference, result.full_text(), latency)
        )
        if i % 10 == 0 or i == len(docs):
            log.info("%s: %d/%d", label, i, len(docs))
    return run


def hardware() -> str:
    cpu = platform.processor() or platform.machine()
    return f"{cpu}, {platform.system()} {platform.release()}, Python {platform.python_version()}"


MANUAL_SECTION = "## Analisis error"


def write_report(path: Path, generated: str) -> None:
    """Regenerate Setup/Hasil but keep hand-written sections from MANUAL_SECTION onward."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        if MANUAL_SECTION in existing:
            head = generated.split(MANUAL_SECTION, 1)[0]
            generated = head + existing[existing.index(MANUAL_SECTION) :]
    path.write_text(generated, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--subset", type=Path, default=REPO_ROOT / "data" / "processed" / "sroie_dev"
    )
    parser.add_argument("--engines", nargs="+", choices=sorted(ENGINES), default=sorted(ENGINES))
    parser.add_argument("--limit", type=int, default=None, help="only the first N docs (debug)")
    parser.add_argument("--no-cache", action="store_true", help="re-run OCR even if cached")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "eval" / "outputs" / "e1")
    parser.add_argument(
        "--report", type=Path, default=REPO_ROOT / "eval" / "reports" / "e1_ocr_dev.md"
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    manifest = json.loads((args.subset / "manifest.json").read_text(encoding="utf-8"))
    docs = load_subset(args.subset)[: args.limit]
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")

    engines: dict[str, dict] = {}
    all_records: list[OcrRecord] = []
    for label in args.engines:
        run_ = run_engine(label, docs, args.out, use_cache=not args.no_cache)
        if not run_.records:
            raise SystemExit(f"{run_.name}: OCR failed on every document, see log")
        engines[run_.name] = {
            **summarize(run_.records),
            "init_s": run_.init_s,
            "retries": run_.retries,
            "failures": len(run_.failed_keys),
            "failed_keys": run_.failed_keys,
        }
        all_records += run_.records

    run = {
        "experiment": "E1",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "subset": args.subset.resolve().relative_to(REPO_ROOT).as_posix(),
        "split": manifest["split"],
        "seed": manifest["seed"],
        "n_docs": len(docs),
        "hardware": hardware(),
        "engines": engines,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"run_{stamp}.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
    rows = per_doc_rows(all_records)
    with (args.out / f"per_doc_{stamp}.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    write_report(args.report, render_report(run))

    for engine, m in engines.items():
        print(
            f"{engine}: CER(ci)={m['cer_ci']:.3f} CER(cs)={m['cer_cs']:.3f} "
            f"WER(ci)={m['wer_ci']:.3f} p95={m['latency_p95_s']:.2f}s "
            f"retries={m['retries']} failures={m['failures']}"
        )
    print(f"report: {args.report}")


if __name__ == "__main__":
    main()
