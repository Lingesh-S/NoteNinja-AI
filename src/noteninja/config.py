"""Settings, read from NOTENINJA_* environment variables and an optional .env file."""

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting NoteNinja reads. Command-line flags override these values."""

    model_config = SettingsConfigDict(env_prefix="NOTENINJA_", env_file=".env", extra="ignore")

    model: str = "qwen3.5:4b"
    ollama_host: str = "http://localhost:11434"
    context_tokens: int = Field(default=16384, ge=2048)
    seed: int = 7
    timeout_seconds: float = Field(default=300, gt=0)
    window_seconds: float = Field(default=240, gt=0)
    overlap_seconds: float = Field(default=30, ge=0)
    quote_match_threshold: int = Field(default=90, ge=50, le=100)
    max_findings: int = Field(default=15, ge=1)
    cache_dir: Path = Field(default=Path("~/.cache/noteninja"), validate_default=True)

    audio_model: Literal["large-v3-turbo", "distil-large-v3.5", "small.en"] = "large-v3-turbo"
    audio_device: Literal["auto", "cuda", "cpu"] = "auto"
    language: str = Field(default="en", pattern=r"^[a-z]{2,3}$")
    vocabulary: str = Field(default="", max_length=300)

    @field_validator("cache_dir")
    @classmethod
    def _expand_user(cls, value: Path) -> Path:
        return value.expanduser()

    @model_validator(mode="after")
    def _overlap_shorter_than_window(self) -> Self:
        if self.overlap_seconds >= self.window_seconds:
            raise ValueError("overlap_seconds must be shorter than window_seconds")
        return self
