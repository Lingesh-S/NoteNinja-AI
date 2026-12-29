import json
from typing import Any

import httpx
import pytest

from noteninja.config import Settings
from noteninja.domain import ModelInfo
from noteninja.errors import ModelOutputError, ModelUnavailableError
from noteninja.llm.client import GenerationRequest
from noteninja.llm.ollama_client import OllamaClient
from noteninja.llm.schemas import ExtractionResult

DIGEST = "d8b0f5e9760c" + "0" * 52
VALID = json.dumps(
    {"points": [{"summary": "s", "quote": "a b c d", "key_terms": ["cwnd"], "importance": "high"}]}
)
INVALID = json.dumps({"points": "not a list"})
REQUEST = GenerationRequest(system="system text", prompt="window text")


DETAILS = {
    "parent_model": "model.gguf",
    "format": "gguf",
    "family": "qwen35",
    "families": ["qwen35"],
    "parameter_size": "4.2B",
    "quantization_level": "Q4_K_M",
}


def model_entry(name: str) -> dict[str, Any]:
    """One /api/tags entry, shaped like a real Ollama 0.40 response."""
    return {
        "name": name,
        "model": name,
        "modified_at": "2026-10-28T10:00:00Z",
        "size": 3_300_000_000,
        "digest": DIGEST,
        "details": {**DETAILS, "context_length": 262144},
        "capabilities": ["completion", "vision", "tools", "thinking"],
    }


def show_response(capabilities: list[str]) -> dict[str, Any]:
    """An /api/show response, shaped like a real Ollama 0.40 response."""
    return {
        "license": "Apache License 2.0",
        "modelfile": "FROM model.gguf",
        "parameters": "temperature 1",
        "template": "{{ .Prompt }}",
        "details": DETAILS,
        "model_info": {"general.architecture": "qwen35", "qwen35.context_length": 262144},
        "capabilities": capabilities,
        "modified_at": "2026-10-28T10:00:00Z",
    }


class FakeOllama:
    """Answers /api/tags, /api/show and /api/chat like an Ollama server would."""

    def __init__(
        self,
        *,
        models: tuple[str, ...] = ("qwen3.5:4b",),
        capabilities: tuple[str, ...] = ("completion", "thinking"),
        replies: tuple[str, ...] = (VALID,),
        chat_status: int = 200,
        failures: list[type[httpx.TransportError]] | None = None,
    ) -> None:
        self.models = models
        self.capabilities = list(capabilities)
        self.replies = list(replies)
        self.chat_status = chat_status
        self.failures = failures or []
        self.chat_bodies: list[dict[str, Any]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.failures:
            raise self.failures.pop(0)("simulated failure", request=request)
        path = request.url.path
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [model_entry(m) for m in self.models]})
        if path == "/api/show":
            return httpx.Response(200, json=show_response(self.capabilities))
        self.chat_bodies.append(json.loads(request.content))
        if self.chat_status != 200:
            error = 'model "qwen3.5:4b" not found, try pulling it first'
            return httpx.Response(self.chat_status, json={"error": error})
        return httpx.Response(
            200,
            json={
                "model": "qwen3.5:4b",
                "created_at": "2026-11-01T10:00:00Z",
                "message": {"role": "assistant", "content": self.replies.pop(0)},
                "done": True,
                "done_reason": "stop",
                "total_duration": 2_500_000_000,
                "prompt_eval_count": 120,
                "eval_count": 45,
            },
        )


@pytest.fixture
def settings(clean_env: None) -> Settings:
    return Settings(ollama_host="http://ollama.test")


def make_client(settings: Settings, fake: FakeOllama, sleeps: list[float]) -> OllamaClient:
    return OllamaClient(settings, transport=httpx.MockTransport(fake.handler), sleep=sleeps.append)


def test_generate_sends_schema_and_options(settings: Settings) -> None:
    fake = FakeOllama()
    result = make_client(settings, fake, []).generate(REQUEST, ExtractionResult)
    body = fake.chat_bodies[0]
    assert body["model"] == "qwen3.5:4b"
    assert body["format"] == ExtractionResult.model_json_schema()
    assert body["options"] == {"temperature": 0, "seed": 7, "num_ctx": 16384}
    assert body["think"] is False
    assert [(m["role"], m["content"]) for m in body["messages"]] == [
        ("system", "system text"),
        ("user", "window text"),
    ]
    assert result.value.points[0].key_terms == ["cwnd"]


def test_think_omitted_without_thinking_capability(settings: Settings) -> None:
    fake = FakeOllama(capabilities=("completion",))
    make_client(settings, fake, []).generate(REQUEST, ExtractionResult)
    assert "think" not in fake.chat_bodies[0]


def test_token_counts_and_duration(settings: Settings) -> None:
    result = make_client(settings, FakeOllama(), []).generate(REQUEST, ExtractionResult)
    assert (result.prompt_tokens, result.output_tokens, result.duration_s) == (120, 45, 2.5)


def test_invalid_output_retried_once(settings: Settings) -> None:
    fake = FakeOllama(replies=(INVALID, VALID))
    result = make_client(settings, fake, []).generate(REQUEST, ExtractionResult)
    assert len(fake.chat_bodies) == 2
    assert "did not match the schema" in fake.chat_bodies[1]["messages"][1]["content"]
    assert result.value.points[0].importance == "high"


def test_invalid_output_twice_raises(settings: Settings) -> None:
    fake = FakeOllama(replies=(INVALID, INVALID))
    with pytest.raises(ModelOutputError):
        make_client(settings, fake, []).generate(REQUEST, ExtractionResult)
    assert len(fake.chat_bodies) == 2


def test_connection_error_retries_then_unavailable(settings: Settings) -> None:
    sleeps: list[float] = []
    fake = FakeOllama(failures=[httpx.ConnectError] * 3)
    with pytest.raises(ModelUnavailableError, match="ollama serve"):
        make_client(settings, fake, sleeps).generate(REQUEST, ExtractionResult)
    assert sleeps == [1.0, 4.0]


def test_timeout_retries(settings: Settings) -> None:
    sleeps: list[float] = []
    fake = FakeOllama(failures=[httpx.ReadTimeout])
    result = make_client(settings, fake, sleeps).generate(REQUEST, ExtractionResult)
    assert sleeps == [1.0]
    assert result.value.points[0].key_terms == ["cwnd"]


def test_repeated_timeouts_unavailable(settings: Settings) -> None:
    fake = FakeOllama(failures=[httpx.ReadTimeout] * 3)
    with pytest.raises(ModelUnavailableError, match="didn't answer"):
        make_client(settings, fake, []).generate(REQUEST, ExtractionResult)


def test_model_not_found_404(settings: Settings) -> None:
    fake = FakeOllama(chat_status=404)
    with pytest.raises(ModelUnavailableError, match=r"ollama pull qwen3.5:4b"):
        make_client(settings, fake, []).generate(REQUEST, ExtractionResult)


def test_other_ollama_error(settings: Settings) -> None:
    fake = FakeOllama(chat_status=500)
    with pytest.raises(ModelUnavailableError, match="Ollama error 500"):
        make_client(settings, fake, []).generate(REQUEST, ExtractionResult)


def test_describe_returns_digest(settings: Settings) -> None:
    info = make_client(settings, FakeOllama(), []).describe()
    assert info == ModelInfo(name="qwen3.5:4b", digest=DIGEST, context_tokens=16384)


def test_describe_accepts_latest_tag(clean_env: None) -> None:
    settings = Settings(ollama_host="http://ollama.test", model="phi4-mini")
    info = make_client(settings, FakeOllama(models=("phi4-mini:latest",)), []).describe()
    assert info.name == "phi4-mini"


def test_describe_missing_model(settings: Settings) -> None:
    with pytest.raises(ModelUnavailableError, match=r"ollama pull qwen3.5:4b"):
        make_client(settings, FakeOllama(models=()), []).describe()


def test_describe_server_down(settings: Settings) -> None:
    sleeps: list[float] = []
    fake = FakeOllama(failures=[httpx.ConnectError])
    with pytest.raises(ModelUnavailableError, match="ollama serve"):
        make_client(settings, fake, sleeps).describe()
    assert sleeps == []  # describe fails fast so `doctor` answers at once


@pytest.mark.parametrize("failure", [httpx.RemoteProtocolError, httpx.ReadError])
def test_dropped_connection_retries_then_unavailable(
    settings: Settings, failure: type[httpx.TransportError]
) -> None:
    # Ollama quitting or restarting mid-call drops the connection instead of refusing it.
    sleeps: list[float] = []
    fake = FakeOllama(failures=[failure] * 3)
    with pytest.raises(ModelUnavailableError, match="ollama serve"):
        make_client(settings, fake, sleeps).generate(REQUEST, ExtractionResult)
    assert sleeps == [1.0, 4.0]


def test_server_that_is_not_ollama(settings: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>some other service</html>")

    client = OllamaClient(settings, transport=httpx.MockTransport(handler), sleep=lambda s: None)
    with pytest.raises(ModelUnavailableError, match="doesn't look like Ollama"):
        client.describe()


def test_proxy_settings_are_ignored(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    # Notes must only ever go to the Ollama host, never through a proxy from the environment.
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
    client = OllamaClient(settings)
    assert client.http_client.trust_env is False


def test_release_request(settings: Settings) -> None:
    bodies: list[tuple[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append((request.url.path, json.loads(request.content)))
        done = {"model": "qwen3.5:4b", "response": "", "done": True, "done_reason": "unload"}
        return httpx.Response(200, json=done)

    OllamaClient(settings, transport=httpx.MockTransport(handler)).release()
    path, body = bodies[0]
    assert path == "/api/generate"
    assert (body["model"], body.get("prompt", ""), body["keep_alive"]) == ("qwen3.5:4b", "", 0)


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ReadTimeout])
def test_release_never_fails(settings: Settings, failure: type[httpx.TransportError]) -> None:
    make_client(settings, FakeOllama(failures=[failure]), []).release()
