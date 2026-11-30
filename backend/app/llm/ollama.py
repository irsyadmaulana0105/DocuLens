"""`LLMClient` backed by a local Ollama server (`POST /api/chat`, non-streaming).

Request fields verified against docs.ollama.com/api/chat (checked 2026-11-30, Ollama v0.40.x):
`format` takes a JSON Schema object (structured outputs, Ollama >= 0.5.0) but the output is
not guaranteed to match, so every response is re-validated with Pydantic and retried a
limited number of times. Durations in the response are nanoseconds.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import httpx
from pydantic import ValidationError

from app.llm.base import LlmError, LlmRequest, LlmResponse, SchemaT

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "hermes3:latest"
DEFAULT_KEEP_ALIVE = "30m"


class OllamaClient:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        keep_alive: str | int = DEFAULT_KEEP_ALIVE,
        max_attempts: int = 3,
        seed: int = 42,
        timeout_s: float = 300.0,  # cold start of a local model can take >30 s
        transport: httpx.BaseTransport | None = None,  # tests inject a mock transport
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._model = model
        self._keep_alive = keep_alive
        self._max_attempts = max_attempts
        self._seed = seed
        self._http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)

    @classmethod
    def from_env(cls, **overrides: Any) -> OllamaClient:
        """Configure from LLM_MODEL, OLLAMA_BASE_URL and OLLAMA_KEEP_ALIVE (see .env.example)."""
        settings: dict[str, Any] = {
            "model": os.environ.get("LLM_MODEL", DEFAULT_MODEL),
            "base_url": os.environ.get("OLLAMA_BASE_URL", DEFAULT_BASE_URL),
            "keep_alive": os.environ.get("OLLAMA_KEEP_ALIVE", DEFAULT_KEEP_ALIVE),
        }
        return cls(**{**settings, **overrides})

    @property
    def model(self) -> str:
        return self._model

    def close(self) -> None:
        self._http.close()

    def build_body(self, request: LlmRequest, schema: type[SchemaT]) -> dict[str, Any]:
        return {
            "model": self._model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.user},  # untrusted text stays here
            ],
            "stream": False,
            "format": schema.model_json_schema(),
            "options": {"temperature": 0, "seed": self._seed},
            "keep_alive": self._keep_alive,
        }

    def generate_json(self, request: LlmRequest, schema: type[SchemaT]) -> LlmResponse:
        body = self.build_body(request, schema)
        start = time.perf_counter()
        last_problem = ""
        for attempt in range(1, self._max_attempts + 1):
            payload = self._post(body, request, attempt)
            if payload is None:
                last_problem = "server or transport error"
                continue
            content = (payload.get("message") or {}).get("content", "")
            try:
                parsed = schema.model_validate_json(content)
            except ValidationError as exc:
                last_problem = f"output does not match schema: {exc.error_count()} error(s)"
                log.warning(
                    "invalid LLM output: document_id=%s model=%s attempt=%d/%d done_reason=%s (%s)",
                    request.document_id,
                    self._model,
                    attempt,
                    self._max_attempts,
                    payload.get("done_reason"),
                    last_problem,
                )
                continue
            return LlmResponse(
                data=parsed.model_dump(mode="json"),
                model=payload.get("model", self._model),
                prompt_version=request.prompt_version,
                latency_s=time.perf_counter() - start,
                input_tokens=payload.get("prompt_eval_count"),
                output_tokens=payload.get("eval_count"),
                attempts=attempt,
            )
        raise LlmError(
            f"document_id={request.document_id} model={self._model}: no valid output after "
            f"{self._max_attempts} attempt(s); last problem: {last_problem}"
        )

    def _post(self, body: dict[str, Any], request: LlmRequest, attempt: int) -> dict | None:
        """POST /api/chat. Returns the JSON body, None for retryable failures, raises otherwise."""
        try:
            response = self._http.post("/api/chat", json=body)
        except httpx.TransportError as exc:
            log.warning(
                "Ollama transport error: document_id=%s attempt=%d (%s)",
                request.document_id,
                attempt,
                exc,
            )
            return None
        if response.status_code >= 500:
            log.warning(
                "Ollama server error %d: document_id=%s attempt=%d (%s)",
                response.status_code,
                request.document_id,
                attempt,
                _error_text(response),
            )
            return None
        if response.status_code >= 400:  # bad request or unknown model: retrying will not help
            raise LlmError(
                f"document_id={request.document_id} model={self._model}: Ollama returned "
                f"{response.status_code}: {_error_text(response)}"
            )
        return response.json()


def _error_text(response: httpx.Response) -> str:
    try:
        return str(response.json().get("error", response.text))
    except ValueError:
        return response.text
