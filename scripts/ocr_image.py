"""OCR one image and print the tokens (score, box, text).

Example (from repo root, backend venv active):
    python scripts/ocr_image.py path/to/receipt.jpg --engine paddleocr

Real field documents must stay outside the repo (NFR-05); pass their path instead.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.pipeline.ocr.base import OcrEngine  # noqa: E402

ENGINE_CHOICES = ("paddleocr", "paddleocr-fast", "tesseract")


def make_engine(name: str) -> OcrEngine:
    if name == "tesseract":
        from app.pipeline.ocr.tesseract import TesseractEngine

        return TesseractEngine()
    from app.pipeline.ocr.paddle import FAST_DET_MODEL, FAST_REC_MODEL, PaddleOcrEngine

    if name == "paddleocr-fast":
        return PaddleOcrEngine(det_model=FAST_DET_MODEL, rec_model=FAST_REC_MODEL)
    return PaddleOcrEngine()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("image", type=Path)
    parser.add_argument("--engine", choices=ENGINE_CHOICES, default="paddleocr")
    parser.add_argument("--text-only", action="store_true", help="print text lines only")
    args = parser.parse_args()

    if not args.image.is_file():
        print(f"File not found: {args.image}", file=sys.stderr)
        return 1
    print(f"Loading engine {args.engine} ...", file=sys.stderr)
    engine = make_engine(args.engine)
    start = time.perf_counter()
    result = engine.run(args.image.read_bytes())
    elapsed = time.perf_counter() - start

    for page in result.pages:
        for t in page.tokens:
            if args.text_only:
                print(t.text)
            else:
                score = f"{t.score:.2f}" if t.score is not None else "  - "
                print(f"{score}  {str(t.bbox):<24}  {t.text}")
    n = sum(len(p.tokens) for p in result.pages)
    print(f"\n{result.engine}: {n} lines in {elapsed:.1f} s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
