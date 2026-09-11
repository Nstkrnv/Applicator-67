"""The one place the backend talks to an LLM.

Credentials come from :mod:`app.config.settings` — never from a request, and
never from the extension.
"""

import logging
from typing import Any

from openai import APIError, AsyncOpenAI, BadRequestError, OpenAIError
from openai.types.chat import ChatCompletion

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


async def generate_text(
    prompt: str,
    *,
    json_mode: bool = False,
    max_tokens: int | None = None,
) -> str:
    """Send ``prompt`` to the configured model and return its text.

    ``json_mode`` asks the API to constrain the reply to a JSON object, which
    removes prose and code fences from the parser's answer. Not every model
    accepts the parameter, so a rejection falls back to a plain call rather
    than failing the request -- the prompt asks for JSON either way.
    """
    settings = get_settings()
    if not settings.LLM_MODEL:
        raise LlmError("LLM_MODEL is not set in config/.env.")

    client = _get_client(settings)
    request: dict[str, Any] = {
        "model": settings.LLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": settings.LLM_TEMPERATURE,
        "max_completion_tokens": max_tokens or settings.LLM_MAX_TOKENS,
    }

    if json_mode:
        request["response_format"] = {"type": "json_object"}

    response = await _create(client, request, retry_without_json_mode=json_mode)

    if not response.choices:
        raise LlmError("OpenAI returned no choices.")

    text = (response.choices[0].message.content or "").strip()
    if not text:
        raise LlmError("OpenAI returned an empty response.")
    return text


async def _create(
    client: AsyncOpenAI,
    request: dict[str, Any],
    *,
    retry_without_json_mode: bool,
) -> ChatCompletion:
    try:
        return await client.chat.completions.create(**request)
    except BadRequestError as error:
        if retry_without_json_mode and "response_format" in str(error):
            logger.warning(
                "%s rejected response_format; retrying without JSON mode", request["model"]
            )
            return await _create(
                client,
                {key: value for key, value in request.items() if key != "response_format"},
                retry_without_json_mode=False,
            )
        logger.exception("OpenAI rejected the request")
        raise LlmError(f"OpenAI rejected the request: {error}") from error
    except APIError as error:
        logger.exception("OpenAI request failed")
        raise LlmError(f"OpenAI request failed: {error}") from error
    except OpenAIError as error:
        logger.exception("OpenAI client error")
        raise LlmError(f"OpenAI client error: {error}") from error
