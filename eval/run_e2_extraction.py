"""E2: field extraction (OCR + LLM) on a prepared SROIE subset.

Uses the OCR results cached by E1, so run E1 for the chosen engine first.
Example (from repo root, backend venv active, Ollama running):
    python eval/run_e2_extraction.py --subset data/processed/sroie_dev

Outputs:
    eval/outputs/llm_cache/<sha256>.json        cached LLM responses (gitignored)
    eval/outputs/e2/run_<timestamp>.json        config + metrics (gitignored)
    eval/outputs/e2/fields_<timestamp>.csv      one row per document and field (input for E3)
    eval/reports/e2_extraction_dev.md           summary table (committed)

LLM responses are cached by (model, prompt version, prompt, schema), so re-running only
recomputes metrics. Latency is taken from the run that produced each cache entry.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

from run_e1_ocr import git_commit, hardware, safe_name, write_report

from app.eval.e2 import DocRun, field_records, load_truth, record_rows, render_report, summarize
from app.llm.base import LlmError
from app.llm.cache import CachedLLMClient
from app.llm.ollama import OllamaClient
from app.pipeline.extract import PROMPT_VERSION, extract
from app.pipeline.ocr.paddle import DEFAULT_DET_MAX_SIDE, DEFAULT_DET_MODEL, DEFAULT_REC_MODEL
from app.pipeline.score import score
from app.pipeline.validate import validate
from app.schemas.ocr import OcrResult

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = REPO_ROOT / "eval" / "outputs"
log = logging.getLogger("e2")

DEFAULT_OCR_ENGINE = (
    f"paddleocr-{version('paddleocr')}-{DEFAULT_DET_MODEL}-{DEFAULT_REC_MODEL}"
    f"-max{DEFAULT_DET_MAX_SIDE}"
)


def load_ocr(ocr_dir: Path, key: str) -> OcrResult:
    path = ocr_dir / f"{safe_name(key)}.json"
    if not path.exists():
        raise SystemExit(f"no cached OCR for {key} in {ocr_dir}; run eval/run_e1_ocr.py first")
    return OcrResult.model_validate(json.loads(path.read_text(encoding="utf-8"))["result"])


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--subset", type=Path, default=REPO_ROOT / "data" / "processed" / "sroie_dev"
    )
    parser.add_argument(
        "--ocr-engine", default=DEFAULT_OCR_ENGINE, help="engine name as cached by E1"
    )
    parser.add_argument("--limit", type=int, default=None, help="only the first N docs (debug)")
    parser.add_argument("--out", type=Path, default=OUTPUTS / "e2")
    parser.add_argument("--llm-cache", type=Path, default=OUTPUTS / "llm_cache")
    parser.add_argument(
        "--report", type=Path, default=REPO_ROOT / "eval" / "reports" / "e2_extraction_dev.md"
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    manifest = json.loads((args.subset / "manifest.json").read_text(encoding="utf-8"))
    truth = load_truth(args.subset)
    keys = list(truth)[: args.limit]
    ocr_dir = OUTPUTS / "e1" / safe_name(args.ocr_engine)
    client = CachedLLMClient(OllamaClient.from_env(), args.llm_cache)

    records, docs, failed = [], [], []
    for i, key in enumerate(keys, start=1):
        ocr = load_ocr(ocr_dir, key)
        try:
            draft = extract(ocr, client, key)
        except LlmError:
            log.exception("extraction failed: document_id=%s", key)
            failed.append(key)
            records += field_records(None, key, truth[key])
            continue
        result = score(draft, validate(draft, ocr), ocr)
        records += field_records(result, key, truth[key])
        docs.append(
            DocRun(key, draft.latency_s, draft.input_tokens, draft.output_tokens, draft.cached)
        )
        if i % 5 == 0 or i == len(keys):
            log.info("%d/%d (last: %.1fs, cached=%s)", i, len(keys), draft.latency_s, draft.cached)

    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    run = {
        "experiment": "E2",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "subset": args.subset.resolve().relative_to(REPO_ROOT).as_posix(),
        "split": manifest["split"],
        "seed": manifest["seed"],
        "n_docs": len(keys),
        "hardware": hardware(),
        "ocr_engine": args.ocr_engine,
        "model": client.model,
        "prompt_version": PROMPT_VERSION,
        "failed_keys": failed,
        "summary": summarize(records, docs),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"run_{stamp}.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
    rows = record_rows(records)
    with (args.out / f"fields_{stamp}.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    write_report(args.report, render_report(run))

    for name, m in [*run["summary"]["fields"].items(), ("micro", run["summary"]["micro"])]:
        print(
            f"{name:15} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} "
            f"EM={m['exact_match']:.3f}"
        )
    print(f"failed: {len(failed)}  report: {args.report}")


if __name__ == "__main__":
    main()
