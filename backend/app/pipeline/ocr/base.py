"""OCR engine interface (docs/architecture.md section 3: OCR stage).

Engines are swappable (Tesseract <-> PaddleOCR) as long as they return an `OcrResult`.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.schemas.ocr import OcrResult


@runtime_checkable
class OcrEngine(Protocol):
    @property
    def name(self) -> str:
        """Engine id including version, e.g. "tesseract-5.4.0"; stored in `OcrResult.engine`."""
        ...

    def run(self, image: bytes) -> OcrResult:
        """OCR a single-page image (JPG/PNG bytes)."""
        ...
