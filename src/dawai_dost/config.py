"""Loads settings from the environment."""

import os
from dataclasses import dataclass
from datetime import time
from pathlib import Path

from dotenv import load_dotenv


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    google_api_key: str | None
    groq_api_key: str | None
    reader_model: str
    backup_reader_model: str
    text_model: str
    backup_text_model: str
    langfuse_public_key: str | None
    langfuse_secret_key: str | None
    langfuse_host: str
    confidence_threshold: float
    morning: time
    afternoon: time
    night: time
    db_path: Path

    @property
    def tracing_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)


def _get(env: dict, name: str) -> str | None:
    value = (env.get(name) or "").strip()
    return value or None


def _time(env: dict, name: str, default: str) -> time:
    raw = _get(env, name) or default
    try:
        return time.fromisoformat(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be HH:MM, got {raw!r}") from e


def load_settings(env: dict | None = None) -> Settings:
    if env is None:
        load_dotenv()
        env = dict(os.environ)
    raw_threshold = _get(env, "CONFIDENCE_THRESHOLD") or "0.8"
    try:
        threshold = float(raw_threshold)
    except ValueError as e:
        raise ConfigError(f"CONFIDENCE_THRESHOLD must be a number, got {raw_threshold!r}") from e
    if not 0 <= threshold <= 1:
        raise ConfigError("CONFIDENCE_THRESHOLD must be between 0 and 1")
    return Settings(
        google_api_key=_get(env, "GOOGLE_API_KEY"),
        groq_api_key=_get(env, "GROQ_API_KEY"),
        reader_model=_get(env, "READER_MODEL") or "gemini-3.5-flash-lite",
        backup_reader_model=_get(env, "BACKUP_READER_MODEL") or "gemini-3.5-flash@low",
        text_model=_get(env, "TEXT_MODEL") or "gemini-3.5-flash-lite",
        backup_text_model=_get(env, "BACKUP_TEXT_MODEL") or "openai/gpt-oss-120b",
        langfuse_public_key=_get(env, "LANGFUSE_PUBLIC_KEY"),
        langfuse_secret_key=_get(env, "LANGFUSE_SECRET_KEY"),
        langfuse_host=_get(env, "LANGFUSE_HOST") or "https://cloud.langfuse.com",
        confidence_threshold=threshold,
        morning=_time(env, "MORNING_TIME", "08:00"),
        afternoon=_time(env, "AFTERNOON_TIME", "14:00"),
        night=_time(env, "NIGHT_TIME", "21:00"),
        db_path=Path(_get(env, "DB_PATH") or "data/medicines.db"),
    )
