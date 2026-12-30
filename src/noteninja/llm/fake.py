"""A scripted model client for tests and offline runs of the pipeline."""

from collections.abc import Callable

from pydantic import BaseModel

from noteninja.domain import ModelInfo
from noteninja.llm.client import Generation, GenerationRequest

Responder = Callable[[GenerationRequest, type[BaseModel]], BaseModel | Exception]

_DEFAULT_INFO = ModelInfo(name="fake", digest="fake-digest", context_tokens=16384)


class FakeLLMClient:
    """Answers each request with whatever `responder` returns, and records every request.

    If the responder returns an exception, the client raises it, which simulates failures.
    """

    def __init__(self, responder: Responder, info: ModelInfo | None = None) -> None:
        self._responder = responder
        self._info = info or _DEFAULT_INFO
        self.requests: list[GenerationRequest] = []
        self.releases = 0

    def generate[T: BaseModel](self, request: GenerationRequest, schema: type[T]) -> Generation[T]:
        self.requests.append(request)
        result = self._responder(request, schema)
        if isinstance(result, Exception):
            raise result
        if not isinstance(result, schema):
            raise TypeError(f"responder returned {type(result).__name__}, not {schema.__name__}")
        return Generation(value=result, prompt_tokens=0, output_tokens=0, duration_s=0.0)

    def describe(self) -> ModelInfo:
        return self._info

    def release(self) -> None:
        self.releases += 1
