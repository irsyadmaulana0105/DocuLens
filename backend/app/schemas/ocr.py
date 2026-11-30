"""OCR stage contract (docs/architecture.md section 3).

Every OCR engine (Tesseract, PaddleOCR, ...) returns an `OcrResult`, so downstream stages
(extract, validate, score) and the CER/WER metrics don't depend on a specific engine.
A token is one text segment as produced by the engine: a word or a whole line.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

BBox = tuple[int, int, int, int]  # (x1, y1, x2, y2) in page pixels, origin top-left


class OcrToken(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int = Field(ge=0)
    text: str
    bbox: BBox
    score: float | None = Field(default=None, ge=0.0, le=1.0)  # None = no score (e.g. GT)

    @field_validator("bbox")
    @classmethod
    def _bbox_ordered(cls, bbox: BBox) -> BBox:
        x1, y1, x2, y2 = bbox
        if x2 < x1 or y2 < y1:
            raise ValueError(f"bbox must satisfy x2 >= x1 and y2 >= y1, got {bbox}")
        return bbox


class OcrPage(BaseModel):
    model_config = ConfigDict(frozen=True)

    page_number: int = Field(ge=1)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    tokens: list[OcrToken] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_token_ids(self) -> OcrPage:
        ids = [t.id for t in self.tokens]
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate token ids on page {self.page_number}")
        return self

    def text(self) -> str:
        """Tokens in engine order, one per line."""
        return "\n".join(t.text for t in self.tokens)


class OcrResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    engine: str = Field(min_length=1)  # e.g. "tesseract-5.3", "paddleocr-3.0", "sroie-gt"
    pages: list[OcrPage] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_page_numbers(self) -> OcrResult:
        numbers = [p.page_number for p in self.pages]
        if len(numbers) != len(set(numbers)):
            raise ValueError("duplicate page numbers")
        return self

    def full_text(self) -> str:
        """All pages in page order, separated by a blank line."""
        ordered = sorted(self.pages, key=lambda p: p.page_number)
        return "\n\n".join(p.text() for p in ordered)
