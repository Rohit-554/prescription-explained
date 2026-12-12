"""Text models and tracing shared by the pipeline steps."""

import os
from functools import cache

from langchain_core.runnables import Runnable
from loguru import logger
from pydantic import BaseModel

from prescription_explained.config import Settings
from prescription_explained.reader import gemini_chat


def text_model(settings: Settings, schema: type[BaseModel]) -> Runnable:
    """Gemini with structured output, falling back to Groq for text-only work."""
    models = []
    if settings.google_api_key:
        chat = gemini_chat(settings.text_model, settings.google_api_key, retries=2)
        models.append(chat.with_structured_output(schema))
    if settings.groq_api_key:
        from langchain_groq import ChatGroq

        chat = ChatGroq(
            model=settings.backup_text_model,
            api_key=settings.groq_api_key,
            temperature=0,
            max_retries=3,  # the free tier's per-minute limit asks for sub-second waits
        )
        # gpt-oss often answers in prose when forced to call a tool; JSON-schema mode holds.
        models.append(chat.with_structured_output(schema, method="json_schema"))
    if not models:
        raise RuntimeError("Set GOOGLE_API_KEY or GROQ_API_KEY.")
    return models[0].with_fallbacks(models[1:]) if len(models) > 1 else models[0]


def tracing_callbacks(settings: Settings) -> list:
    """A Langfuse callback when keys are set; otherwise nothing, and the app still works."""
    if not settings.tracing_enabled:
        return []
    return [_langfuse_handler(settings.langfuse_public_key, settings.langfuse_secret_key,
                              settings.langfuse_host)]  # fmt: skip


@cache
def _langfuse_handler(public_key: str, secret_key: str, host: str):
    from langfuse import Langfuse
    from langfuse.langchain import CallbackHandler

    os.environ.setdefault("LANGFUSE_HOST", host)
    Langfuse(public_key=public_key, secret_key=secret_key, host=host)
    logger.info("Tracing to Langfuse")
    return CallbackHandler(public_key=public_key)
