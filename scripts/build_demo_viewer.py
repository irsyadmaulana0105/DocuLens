"""Build a static, local demo viewer of pipeline results (prototype for the M3 review UI).

Runs OCR (cached by E1) -> extract (LLM cache from E2) -> validate -> score for each receipt
of a prepared subset and writes one HTML file that shows the receipt image, the extracted
fields with confidence and validation, and highlights each field's source box (FR-31).

Example (from repo root, backend venv active; run E1 and E2 first so everything is cached):
    python scripts/build_demo_viewer.py
    start eval/outputs/demo/index.html

The output stays under eval/outputs/ (gitignored): it references dataset images, which must
not be published.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))
sys.path.insert(0, str(REPO_ROOT / "eval"))

from run_e2_extraction import DEFAULT_OCR_ENGINE, OUTPUTS, load_ocr  # noqa: E402
from run_e1_ocr import safe_name  # noqa: E402

from app.eval.e2 import load_truth  # noqa: E402
from app.eval.metrics.field_f1 import SROIE_FIELDS, match_key  # noqa: E402
from app.llm.base import LlmError  # noqa: E402
from app.llm.cache import CachedLLMClient  # noqa: E402
from app.llm.ollama import OllamaClient  # noqa: E402
from app.pipeline.extract import PROMPT_VERSION, extract  # noqa: E402
from app.pipeline.score import score  # noqa: E402
from app.pipeline.validate import validate  # noqa: E402

log = logging.getLogger("demo")
TEMPLATE = Path(__file__).with_name("demo_viewer_template.html")


def doc_entry(key: str, subset: Path, out_dir: Path, ocr_dir: Path, client, truth) -> dict:
    ocr = load_ocr(ocr_dir, key)
    page = ocr.pages[0]
    entry = {
        "key": key,
        "image": Path(os.path.relpath(subset / f"{key}.jpg", out_dir)).as_posix(),
        "width": page.width,
        "height": page.height,
        "tokens": [{"text": t.text, "bbox": t.bbox, "score": t.score} for t in page.tokens],
        "fields": {},
        "error": None,
    }
    try:
        draft = extract(ocr, client, key)
    except LlmError as exc:
        log.exception("extraction failed: document_id=%s", key)
        entry["error"] = str(exc)
        return entry
    result = score(draft, validate(draft, ocr), ocr)
    entry["latency_s"] = round(draft.latency_s, 1)
    for name, field in result.fields.items():
        expected = truth.get(name)
        entry["fields"][name] = {
            "value": field.value,
            "confidence": field.confidence,
            "source": field.source.model_dump() if field.source else None,
            "validation": [r.model_dump() for r in field.validation],
            "expected": expected,
            "correct": None
            if name not in SROIE_FIELDS
            else match_key(name, field.value) == match_key(name, expected),
        }
    return entry


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--subset", type=Path, default=REPO_ROOT / "data" / "processed" / "sroie_dev"
    )
    parser.add_argument("--ocr-engine", default=DEFAULT_OCR_ENGINE)
    parser.add_argument("--llm-cache", type=Path, default=OUTPUTS / "llm_cache")
    parser.add_argument("--out", type=Path, default=OUTPUTS / "demo" / "index.html")
    parser.add_argument("--threshold", type=float, default=0.85, help="review threshold")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    out_dir = args.out.parent.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    truth = load_truth(args.subset)
    ocr_dir = OUTPUTS / "e1" / safe_name(args.ocr_engine)
    client = CachedLLMClient(OllamaClient.from_env(), args.llm_cache)

    docs = []
    for i, key in enumerate(truth, start=1):
        docs.append(doc_entry(key, args.subset.resolve(), out_dir, ocr_dir, client, truth[key]))
        print(f"\r{i}/{len(truth)}", end="", file=sys.stderr)
    print(file=sys.stderr)

    data = {
        "ocr_engine": args.ocr_engine,
        "model": client.model,
        "prompt_version": PROMPT_VERSION,
        "threshold": args.threshold,
        "scored_fields": list(SROIE_FIELDS),
        "docs": docs,
    }
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", blob)
    args.out.write_text(html, encoding="utf-8")
    print(f"viewer: {args.out}")


if __name__ == "__main__":
    main()
