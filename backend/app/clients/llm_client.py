"""The one place the backend talks to an LLM.

Credentials come from :mod:`app.config.settings` — never from a request, and
never from the extension.
"""

import logging

from openai import APIError, AsyncOpenAI, OpenAIError

from app.config.settings import Settings, get_settings

logger = logging.getLogger(__name__)

_client: AsyncOpenAI | None = None


class LlmError(RuntimeError):
    """The model could not be reached, or returned nothing usable."""


def _get_client(settings: Settings) -> AsyncOpenAI:
    """One client for the process, built on first use.

    Creating it lazily keeps a missing key from breaking app import — the
    server starts, and the failure surfaces as a clear error on the first
    request instead.
    """
    global _client
    if _client is None:
        if not settings.LLM_API_KEY:
            raise LlmError("LLM_API_KEY is not set in config/.env.")
        _client = AsyncOpenAI(
            api_key=settings.LLM_API_KEY,
            timeout=settings.LLM_TIMEOUT_SECONDS,
        )
    return _client


async def generate_text(prompt: str) -> str:
    """Send ``prompt`` to the configured model and return its text."""
    settings = get_settings()
    if not settings.LLM_MODEL:
        raise LlmError("LLM_MODEL is not set in config/.env.")

    client = _get_client(settings)

    try:
        response = await client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=settings.LLM_TEMPERATURE,
            max_completion_tokens=settings.LLM_MAX_TOKENS,
        )
    except APIError as error:
        logger.exception("OpenAI request failed")
        raise LlmError(f"OpenAI request failed: {error}") from error
    except OpenAIError as error:
        logger.exception("OpenAI client error")
        raise LlmError(f"OpenAI client error: {error}") from error

    if not response.choices:
        raise LlmError("OpenAI returned no choices.")

    text = (response.choices[0].message.content or "").strip()
    if not text:
        raise LlmError("OpenAI returned an empty response.")
    return text
