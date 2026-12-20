import json

import pytest
from pydantic import ValidationError

from noteninja.errors import ModelOutputError
from noteninja.llm.client import GenerationRequest, LLMClient
from noteninja.llm.fake import FakeLLMClient
from noteninja.llm.schemas import ComparisonResult, ExtractedPoint, ExtractionResult

REQUEST = GenerationRequest(system="system text", prompt="window text")


def extraction() -> ExtractionResult:
    point = ExtractedPoint(
        summary="cwnd doubles each round trip",
        quote="cwnd doubles every round trip",
        key_terms=["cwnd"],
        importance="high",
    )
    return ExtractionResult(points=[point])


def test_fake_returns_generation() -> None:
    fake = FakeLLMClient(lambda request, schema: extraction())
    generation = fake.generate(REQUEST, ExtractionResult)
    assert isinstance(generation.value, ExtractionResult)
    assert generation.value.points[0].key_terms == ["cwnd"]
    assert (generation.prompt_tokens, generation.output_tokens) == (0, 0)


def test_fake_raises_returned_exception() -> None:
    fake = FakeLLMClient(lambda request, schema: ModelOutputError("bad reply"))
    with pytest.raises(ModelOutputError, match="bad reply"):
        fake.generate(REQUEST, ExtractionResult)


def test_fake_rejects_wrong_type() -> None:
    fake = FakeLLMClient(lambda request, schema: extraction())
    with pytest.raises(TypeError):
        fake.generate(REQUEST, ComparisonResult)


def test_fake_records_requests() -> None:
    fake = FakeLLMClient(lambda request, schema: extraction())
    second = GenerationRequest(system="system text", prompt="another window", think=True)
    fake.generate(REQUEST, ExtractionResult)
    fake.generate(second, ExtractionResult)
    assert fake.requests == [REQUEST, second]


def test_schemas_have_no_timestamps() -> None:
    schemas = json.dumps(ExtractionResult.model_json_schema()) + json.dumps(
        ComparisonResult.model_json_schema()
    )
    assert '"start"' not in schemas
    assert '"end"' not in schemas


def test_key_terms_bounds() -> None:
    with pytest.raises(ValidationError):
        ExtractedPoint(summary="s", quote="q", key_terms=[], importance="low")
    with pytest.raises(ValidationError):
        ExtractedPoint(summary="s", quote="q", key_terms=["a"] * 6, importance="low")


def test_fake_satisfies_protocol() -> None:
    client: LLMClient = FakeLLMClient(lambda request, schema: extraction())
    assert client.describe().name == "fake"
    assert client.generate(REQUEST, ExtractionResult).value == extraction()
