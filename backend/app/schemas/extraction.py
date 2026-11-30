"""Extraction contracts (docs/extraction-schema.md).

`LlmExtraction` is what the LLM must return (validated by Pydantic, also sent to Ollama as the
structured-output schema). Values are copied raw from the document; normalization (ISO dates,
decimal amounts, default currency) happens in the validator, not in the prompt.

`ExtractionDraft` is the pipeline output of the Extract stage: each field keeps its raw value
and the OCR tokens it came from, so the UI can highlight the source (FR-31).
`line_items` are left out for now to keep the generated output short (ADR-006).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.ocr import BBox

FIELD_NAMES = (
    "vendor_name",
    "document_date",
    "invoice_number",
    "currency",
    "subtotal",
    "tax",
    "total",
)


class FieldGuess(BaseModel):
    value: str | None = None
    lines: list[int] = Field(default_factory=list)


class LlmExtraction(BaseModel):
    vendor_name: FieldGuess
    document_date: FieldGuess
    invoice_number: FieldGuess
    currency: FieldGuess
    subtotal: FieldGuess
    tax: FieldGuess
    total: FieldGuess


class SourceToken(BaseModel):
    model_config = ConfigDict(frozen=True)

    page: int = Field(ge=1)
    token_id: int = Field(ge=0)
    bbox: BBox


class DraftField(BaseModel):
    model_config = ConfigDict(frozen=True)

    value: str | None
    sources: list[SourceToken] = Field(default_factory=list)
    invalid_lines: list[int] = Field(default_factory=list)  # line numbers the LLM made up


class ExtractionDraft(BaseModel):
    model_config = ConfigDict(frozen=True)

    document_id: str
    ocr_engine: str
    model: str
    prompt_version: str
    fields: dict[str, DraftField]
    latency_s: float = Field(ge=0)
    input_tokens: int | None = None
    output_tokens: int | None = None
    attempts: int = Field(ge=1)
    cached: bool = False
