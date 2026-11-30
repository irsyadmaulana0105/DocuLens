"""Disk cache for LLM outputs, keyed by (document, model, prompt version, schema).

Lets evaluations be recomputed without calling the model again (evaluation-plan section 7).
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from pydantic import BaseModel, ValidationError

from app.llm.base import LLMClient, LlmRequest, LlmResponse, SchemaT

log = logging.getLogger(__name__)


def cache_key(request: LlmRequest, model: str, schema: type[BaseModel]) -> str:
    payload = {
        "model": model,
        "prompt_version": request.prompt_version,
        "system": request.system,
        "user": request.user,
        "schema": schema.model_json_schema(),
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


class CachedLLMClient:
    """Wraps any `LLMClient`; a hit returns the stored response without calling the model."""

    def __init__(self, inner: LLMClient, cache_dir: Path) -> None:
        self._inner = inner
        self._dir = cache_dir
        self._dir.mkdir(parents=True, exist_ok=True)

    @property
    def model(self) -> str:
        return self._inner.model

    def generate_json(self, request: LlmRequest, schema: type[SchemaT]) -> LlmResponse:
        key = cache_key(request, self.model, schema)
        path = self._dir / f"{key}.json"
        if path.exists():
            cached = self._load(path, request, schema)
            if cached is not None:
                return cached
        response = self._inner.generate_json(request, schema)
        path.write_text(response.model_dump_json(), encoding="utf-8")
        return response

    def _load(self, path: Path, request: LlmRequest, schema: type[SchemaT]) -> LlmResponse | None:
        try:
            response = LlmResponse.model_validate_json(path.read_text(encoding="utf-8"))
            schema.model_validate(response.data)
        except (ValidationError, ValueError) as exc:
            log.warning(
                "ignoring invalid cache entry %s: document_id=%s (%s)",
                path.name,
                request.document_id,
                exc,
            )
            return None
        return response.model_copy(update={"cached": True})
