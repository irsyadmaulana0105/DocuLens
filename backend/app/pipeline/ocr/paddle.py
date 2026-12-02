"""PaddleOCR 3.x engine on CPU (ADR-009, models chosen in ADR-011).

Tokens are text lines, as returned by PaddleOCR's recognizer, in its output order.
`score` is the recognition score; boxes are axis-aligned (x1, y1, x2, y2).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.schemas.ocr import OcrPage, OcrResult, OcrToken

# PP-OCRv6 medium: most accurate config in the E1 sweep (BoW F1 0.90 vs 0.69), ~9x slower (ADR-011).
DEFAULT_DET_MODEL = "PP-OCRv6_medium_det"
DEFAULT_REC_MODEL = "PP-OCRv6_medium_rec"
# Fast fallback, e.g. for interactive use or low-end CPUs.
FAST_DET_MODEL = "PP-OCRv5_mobile_det"
FAST_REC_MODEL = "PP-OCRv5_mobile_rec"
# Longest side fed to text detection. Large SROIE scans (~2500x3500) otherwise go in at full
# size, and we saw sporadic "Unknown exception" failures there; 1280 kept CER unchanged (ADR-009).
DEFAULT_DET_MAX_SIDE = 1280


def parse_prediction(
    res: Mapping[str, Any], width: int | None = None, height: int | None = None
) -> OcrPage:
    """Convert one PaddleOCR `predict()` result (keys rec_texts/rec_scores/rec_boxes) to a page."""
    texts: Sequence[str] = res["rec_texts"]
    scores: Sequence[float] = res["rec_scores"]
    boxes: Sequence[Sequence[int]] = res["rec_boxes"]
    if not len(texts) == len(scores) == len(boxes):
        raise ValueError(
            f"PaddleOCR output length mismatch: {len(texts)} texts, "
            f"{len(scores)} scores, {len(boxes)} boxes"
        )
    tokens: list[OcrToken] = []
    for text, score, box in zip(texts, scores, boxes, strict=True):
        text = str(text).strip()
        if not text:
            continue
        x1, y1, x2, y2 = (int(v) for v in box)  # numpy int16 -> int
        tokens.append(
            OcrToken(
                id=len(tokens),
                text=text,
                bbox=(x1, y1, x2, y2),
                score=min(max(float(score), 0.0), 1.0),
            )
        )
    return OcrPage(page_number=1, width=width, height=height, tokens=tokens)


class PaddleOcrEngine:
    """`OcrEngine` implementation backed by PaddleOCR (text detection + recognition only)."""

    def __init__(
        self,
        det_model: str = DEFAULT_DET_MODEL,
        rec_model: str = DEFAULT_REC_MODEL,
        device: str = "cpu",
        det_max_side: int = DEFAULT_DET_MAX_SIDE,
    ) -> None:
        import paddleocr  # heavy import; only when the engine is actually used

        self._ocr = paddleocr.PaddleOCR(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            text_detection_model_name=det_model,
            text_recognition_model_name=rec_model,
            device=device,
            text_det_limit_type="max",
            text_det_limit_side_len=det_max_side,
        )
        self._name = f"paddleocr-{paddleocr.__version__}-{det_model}-{rec_model}-max{det_max_side}"

    @property
    def name(self) -> str:
        return self._name

    def run(self, image: bytes) -> OcrResult:
        import cv2
        import numpy as np

        array = cv2.imdecode(np.frombuffer(image, dtype=np.uint8), cv2.IMREAD_COLOR)  # BGR
        if array is None:
            raise ValueError("could not decode image bytes")
        height, width = array.shape[:2]
        results = list(self._ocr.predict(array))
        if len(results) != 1:
            raise ValueError(f"expected 1 PaddleOCR result for one image, got {len(results)}")
        page = parse_prediction(results[0], width=width, height=height)
        return OcrResult(engine=self.name, pages=[page])
