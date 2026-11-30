"""Provider-agnostic LLM interface (ADR-005, docs/architecture.md section 8).

Pipeline stages depend only on `LLMClient`; Ollama is one implementation. System
instructions and untrusted document text are always passed separately (CLAUDE.md rule 6).
"""

from __future__ import annotations

from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LlmRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    document_id: str = Field(min_length=1)  # for logs and the cache key
    system: str  # trusted instructions
    user: str  # untrusted content (OCR text); never merged into `system`
    prompt_version: str = Field(min_length=1)


class LlmResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    data: dict  # validated against the requested schema, dumped to JSON-compatible types
    model: str
    prompt_version: str
    latency_s: float = Field(ge=0)
    input_tokens: int | None = None
    output_tokens: int | None = None
    attempts: int = Field(default=1, ge=1)
    cached: bool = False


class LlmError(RuntimeError):
    """The provider failed or never returned JSON matching the schema."""


@runtime_checkable
class LLMClient(Protocol):
    @property
    def model(self) -> str: ...

    def generate_json(self, request: LlmRequest, schema: type[SchemaT]) -> LlmResponse:
        """Return output validated against `schema`, or raise `LlmError`."""
        ...
