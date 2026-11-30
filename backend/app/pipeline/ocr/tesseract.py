"""Tesseract engine via pytesseract (baseline for experiment E1).

Requires the Tesseract binary on PATH, or its path in `tesseract_cmd` / env `TESSERACT_CMD`.
Tokens are words, in Tesseract's reading order; `score` is Tesseract's word confidence
scaled from 0-100 to 0-1.
"""

from __future__ import annotations

import io
import os
from collections.abc import Mapping, Sequence
from typing import Any

from app.schemas.ocr import OcrPage, OcrResult, OcrToken

WORD_LEVEL = 5


def parse_image_to_data(
    data: Mapping[str, Sequence[Any]], width: int | None = None, height: int | None = None
) -> OcrPage:
    """Convert `pytesseract.image_to_data(..., output_type=Output.DICT)` into an `OcrPage`.

    Keeps only word-level rows with non-blank text. Confidence -1 (no score) becomes None.
    """
    tokens: list[OcrToken] = []
    for i, level in enumerate(data["level"]):
        text = str(data["text"][i]).strip()
        if int(level) != WORD_LEVEL or not text:
            continue
        left, top = int(data["left"][i]), int(data["top"][i])
        right, bottom = left + int(data["width"][i]), top + int(data["height"][i])
        conf = float(data["conf"][i])
        score = None if conf < 0 else min(conf / 100.0, 1.0)
        tokens.append(
            OcrToken(id=len(tokens), text=text, bbox=(left, top, right, bottom), score=score)
        )
    return OcrPage(page_number=1, width=width, height=height, tokens=tokens)


class TesseractEngine:
    """`OcrEngine` implementation backed by the Tesseract CLI."""

    def __init__(
        self, lang: str = "eng", config: str = "", tesseract_cmd: str | None = None
    ) -> None:
        import pytesseract  # imported lazily so the module loads without the OCR extra

        tesseract_cmd = tesseract_cmd or os.environ.get("TESSERACT_CMD")
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        self._pytesseract = pytesseract
        self.lang = lang
        self.config = config
        self._name = f"tesseract-{pytesseract.get_tesseract_version()}"

    @property
    def name(self) -> str:
        return self._name

    def run(self, image: bytes) -> OcrResult:
        from PIL import Image

        with Image.open(io.BytesIO(image)) as img:
            img = img.convert("RGB")
            data = self._pytesseract.image_to_data(
                img,
                lang=self.lang,
                config=self.config,
                output_type=self._pytesseract.Output.DICT,
            )
            page = parse_image_to_data(data, width=img.width, height=img.height)
        return OcrResult(engine=self.name, pages=[page])
