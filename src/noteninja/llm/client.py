"""The interface the pipeline uses to talk to a model."""

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel

from noteninja.domain import ModelInfo


class GenerationRequest(BaseModel, frozen=True):
    """One call to the model: instructions, input and whether it may think first."""

    system: str
    prompt: str
    think: bool = False


@dataclass(frozen=True)
class Generation[T: BaseModel]:
    """A validated model reply and what it cost."""

    value: T
    prompt_tokens: int
    output_tokens: int
    duration_s: float


class LLMClient(Protocol):
    """Anything that can turn a request into a schema-checked reply."""

    def generate[T: BaseModel](self, request: GenerationRequest, schema: type[T]) -> Generation[T]:
        """Return the model's reply, validated against `schema`."""
        ...

    def describe(self) -> ModelInfo:
        """Name and digest of the model, or ModelUnavailableError if it can't be used."""
        ...

    def release(self) -> None:
        """Free the memory the model uses, if any. The next call loads it again. Never raises."""
        ...
