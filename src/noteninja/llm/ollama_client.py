"""Model client for an Ollama server running open-weight models."""

import contextlib
import json
import time
from collections.abc import Callable

import httpx
import ollama
from pydantic import BaseModel, ValidationError

from noteninja.config import Settings
from noteninja.domain import ModelInfo
from noteninja.errors import ModelOutputError, ModelUnavailableError
from noteninja.llm.client import Generation, GenerationRequest

BACKOFF_SECONDS = (1.0, 4.0)
_RETRY_NOTE = "\n\nYour last reply did not match the schema: {error}. Reply again with JSON only."


class OllamaClient:
    """Calls Ollama's chat API with a JSON schema, temperature 0 and a fixed seed."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings
        self._sleep = sleep
        # trust_env=False: requests go straight to the Ollama host, never through a proxy set in
        # the environment or the system settings, which would see the notes and break localhost.
        self._client = ollama.Client(
            host=settings.ollama_host,
            timeout=settings.timeout_seconds,
            transport=transport,
            trust_env=False,
        )
        self._thinking: bool | None = None

    @property
    def http_client(self) -> httpx.Client:
        """The HTTP client that talks to Ollama."""
        client: httpx.Client = self._client._client
        return client

    def describe(self) -> ModelInfo:
        """Find the configured model in Ollama's list. Fails fast, without retries."""
        listing = self._call(self._client.list, retry=False)
        wanted = {self._settings.model, f"{self._settings.model}:latest"}
        for entry in listing.models:
            if entry.model in wanted:
                return ModelInfo(
                    name=self._settings.model,
                    digest=entry.digest or "",
                    context_tokens=self._settings.context_tokens,
                )
        raise ModelUnavailableError(self._pull_hint())

    def generate[T: BaseModel](self, request: GenerationRequest, schema: type[T]) -> Generation[T]:
        """Ask for a reply that matches `schema`, retrying once if it doesn't."""
        response = self._chat(request, request.prompt, schema)
        try:
            value = schema.model_validate_json(response.message.content or "")
        except ValidationError as first:
            retry_prompt = request.prompt + _RETRY_NOTE.format(error=_summarise(first))
            response = self._chat(request, retry_prompt, schema)
            try:
                value = schema.model_validate_json(response.message.content or "")
            except ValidationError as second:
                raise ModelOutputError(
                    f"The model's reply didn't match the expected format: {_summarise(second)}"
                ) from second
        return Generation(
            value=value,
            prompt_tokens=response.prompt_eval_count or 0,
            output_tokens=response.eval_count or 0,
            duration_s=(response.total_duration or 0) / 1e9,
        )

    def release(self) -> None:
        """Ask Ollama to unload the model now. It otherwise stays in GPU memory for minutes."""
        failures = (ConnectionError, httpx.HTTPError, ollama.ResponseError, ValueError)
        with contextlib.suppress(*failures):
            self._client.generate(model=self._settings.model, prompt="", keep_alive=0)

    def _chat(
        self, request: GenerationRequest, prompt: str, schema: type[BaseModel]
    ) -> ollama.ChatResponse:
        think = request.think if self._supports_thinking() else None
        return self._call(
            lambda: self._client.chat(
                model=self._settings.model,
                messages=[
                    {"role": "system", "content": request.system},
                    {"role": "user", "content": prompt},
                ],
                format=schema.model_json_schema(),
                options={
                    "temperature": 0,
                    "seed": self._settings.seed,
                    "num_ctx": self._settings.context_tokens,
                },
                think=think,
            )
        )

    def _supports_thinking(self) -> bool:
        # Thinking-capable models (such as Qwen3.5) think by default, so they need an explicit
        # think=False. Models without the capability get no `think` field at all.
        if self._thinking is None:
            shown = self._call(lambda: self._client.show(self._settings.model))
            self._thinking = "thinking" in (shown.capabilities or [])
        return self._thinking

    def _call[R](self, operation: Callable[[], R], *, retry: bool = True) -> R:
        attempt = 0
        while True:
            try:
                return operation()
            except (ConnectionError, httpx.TransportError) as error:
                if not retry or attempt >= len(BACKOFF_SECONDS):
                    raise ModelUnavailableError(self._unreachable(error)) from error
                self._sleep(BACKOFF_SECONDS[attempt])
                attempt += 1
            except (json.JSONDecodeError, ValidationError) as error:
                raise ModelUnavailableError(
                    f"The server at {self._settings.ollama_host} doesn't look like Ollama: "
                    "its reply wasn't what Ollama sends. Check NOTENINJA_OLLAMA_HOST."
                ) from error
            except ollama.ResponseError as error:
                if error.status_code == 404:
                    raise ModelUnavailableError(self._pull_hint()) from error
                raise ModelUnavailableError(
                    f"Ollama error {error.status_code}: {error.error}"
                ) from error

    def _pull_hint(self) -> str:
        model = self._settings.model
        return f"Model {model} is not pulled. Run: ollama pull {model}"

    def _unreachable(self, error: Exception) -> str:
        host = self._settings.ollama_host
        if isinstance(error, httpx.TimeoutException):
            seconds = f"{self._settings.timeout_seconds:g}"
            return (
                f"Ollama at {host} didn't answer within {seconds} seconds. "
                "Try a smaller model, or raise NOTENINJA_TIMEOUT_SECONDS."
            )
        if isinstance(error, ConnectionError | httpx.ConnectError):
            return f"Can't reach Ollama at {host}. Start it with: ollama serve"
        return (
            f"Lost the connection to Ollama at {host}. "
            "Check that it's still running, or start it with: ollama serve"
        )


def _summarise(error: ValidationError) -> str:
    first = error.errors()[0]
    location = ".".join(str(part) for part in first["loc"]) or "reply"
    return f"{location}: {first['msg']}"
