from pathlib import Path

import pytest
from pydantic import BaseModel

from app.llm.base import LLMClient, LlmError, LlmRequest, LlmResponse
from app.llm.cache import CachedLLMClient, cache_key


class Total(BaseModel):
    total: str | None


class Other(BaseModel):
    vendor: str | None


class FakeClient:
    def __init__(self, model: str = "fake:1") -> None:
        self._model = model
        self.calls = 0

    @property
    def model(self) -> str:
        return self._model

    def generate_json(self, request: LlmRequest, schema: type[BaseModel]) -> LlmResponse:
        self.calls += 1
        return LlmResponse(
            data={"total": "9.00"},
            model=self._model,
            prompt_version=request.prompt_version,
            latency_s=1.5,
        )


def req(**overrides: str) -> LlmRequest:
    base = {"document_id": "X1", "system": "extract", "user": "TOTAL 9.00", "prompt_version": "v1"}
    return LlmRequest(**{**base, **overrides})


def test_fake_client_satisfies_protocol() -> None:
    assert isinstance(FakeClient(), LLMClient)


def test_miss_then_hit(tmp_path: Path) -> None:
    inner = FakeClient()
    client = CachedLLMClient(inner, tmp_path)
    first = client.generate_json(req(), Total)
    second = client.generate_json(req(), Total)
    assert inner.calls == 1
    assert (first.cached, second.cached) == (False, True)
    assert second.data == {"total": "9.00"}
    assert second.latency_s == 1.5  # original latency is kept


@pytest.mark.parametrize(
    "change", [{"prompt_version": "v2"}, {"user": "TOTAL 9.80"}, {"system": "other"}]
)
def test_key_changes_with_request(change: dict[str, str]) -> None:
    assert cache_key(req(), "m", Total) != cache_key(req(**change), "m", Total)


def test_key_changes_with_model_and_schema() -> None:
    assert cache_key(req(), "m1", Total) != cache_key(req(), "m2", Total)
    assert cache_key(req(), "m", Total) != cache_key(req(), "m", Other)


def test_key_ignores_document_id() -> None:
    # same content under another id is the same LLM call
    assert cache_key(req(), "m", Total) == cache_key(req(document_id="X2"), "m", Total)


def test_corrupt_entry_is_ignored_and_rewritten(tmp_path: Path) -> None:
    inner = FakeClient()
    client = CachedLLMClient(inner, tmp_path)
    (tmp_path / f"{cache_key(req(), inner.model, Total)}.json").write_text("{not json")
    assert client.generate_json(req(), Total).cached is False
    assert inner.calls == 1
    assert client.generate_json(req(), Total).cached is True


def test_entry_not_matching_schema_is_ignored(tmp_path: Path) -> None:
    inner = FakeClient()
    client = CachedLLMClient(inner, tmp_path)
    bad = LlmResponse(data={"total": 1}, model=inner.model, prompt_version="v1", latency_s=0)
    (tmp_path / f"{cache_key(req(), inner.model, Total)}.json").write_text(bad.model_dump_json())
    assert client.generate_json(req(), Total).cached is False


def test_errors_are_not_cached(tmp_path: Path) -> None:
    class Failing(FakeClient):
        def generate_json(self, request: LlmRequest, schema: type[BaseModel]) -> LlmResponse:
            self.calls += 1
            raise LlmError("boom")

    inner = Failing()
    client = CachedLLMClient(inner, tmp_path)
    for _ in range(2):
        with pytest.raises(LlmError):
            client.generate_json(req(), Total)
    assert inner.calls == 2
    assert list(tmp_path.iterdir()) == []
