"""Fallback vacancy parsing: page in, the missing fields out.

The deterministic parsers in the extension always run first. This is only asked
about what they could not resolve, and it answers about nothing else.
"""

import json
import logging

from app.clients.llm_client import LlmError, generate_text
from app.config.config_files import load_parser_prompt, load_required_parser_fields
from app.prompts.parser_prompt import build_parser_prompt
from app.schemas.parser import RESOLVABLE_FIELDS, ParserRequest

logger = logging.getLogger(__name__)

#: A parse answer is a handful of short strings plus, at worst, a full
#: description. Larger than the cover letter's budget for that reason.
MAX_TOKENS = 1_500


class ParserRequestError(ValueError):
    """The caller asked for a field the configuration does not allow."""


def fields_the_model_may_resolve() -> list[str]:
    """``REQUIRED_PARSER_FIELDS`` minus the ones the model must never supply.

    ``url`` is required of a parse but comes from the address bar, so it is
    dropped here rather than in the config file -- the file describes a
    complete vacancy, not a division of labour.
    """
    configured = load_required_parser_fields()
    return [field for field in configured if field in RESOLVABLE_FIELDS]


def validate_missing_fields(missing_fields: list[str]) -> None:
    """Reject anything the configuration does not list as required."""
    allowed = fields_the_model_may_resolve()
    rejected = [field for field in missing_fields if field not in allowed]

    if rejected:
        raise ParserRequestError(
            f"{rejected} cannot be resolved by the fallback parser. "
            f"REQUIRED_PARSER_FIELDS in config/.env allows {allowed}."
        )


async def resolve_missing_fields(request: ParserRequest) -> dict[str, str | None]:
    """Ask the model for ``request.missing_fields`` and nothing else."""
    validate_missing_fields(request.missing_fields)

    prompt = build_parser_prompt(
        parser_prompt=load_parser_prompt(),
        url=request.url,
        page_text=request.page_text,
        parsed_vacancy=request.parsed_vacancy,
        missing_fields=request.missing_fields,
    )
    logger.info(
        "Resolving %s for %s (page text: %d chars, prompt: %d chars)",
        request.missing_fields,
        request.url,
        len(request.page_text),
        len(prompt),
    )

    answer = _as_json_object(await generate_text(prompt, json_mode=True, max_tokens=MAX_TOKENS))

    # Built from the request, not from the answer: a key the caller did not ask
    # about cannot appear, and one it did ask about is always present.
    resolved = {field: _coerce(answer.get(field)) for field in request.missing_fields}
    logger.info(
        "Resolved %s, still missing %s",
        [field for field, value in resolved.items() if value is not None],
        [field for field, value in resolved.items() if value is None],
    )
    return resolved


def _as_json_object(raw: str) -> dict[str, object]:
    """Parse the model's reply, tolerating a code fence around it.

    JSON mode makes fences unlikely, but the client falls back to a plain call
    for models that reject the parameter, and those do fence their output.
    """
    text = raw.strip()

    if text.startswith("```"):
        fenced = text.split("```")
        text = fenced[1] if len(fenced) > 1 else text
        if text.lstrip().lower().startswith("json"):
            text = text.lstrip()[len("json") :]

    try:
        answer = json.loads(text)
    except json.JSONDecodeError as error:
        raise LlmError(f"The model did not return JSON: {error}") from error

    if not isinstance(answer, dict):
        raise LlmError("The model returned JSON that was not an object.")

    return answer


def _coerce(value: object) -> str | None:
    """Reduce whatever the model returned to text, or to nothing.

    Anything that is not usable text becomes ``None``. A field the model got
    wrong shaped is a field it did not resolve -- never a value to pass on.
    """
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None

    if isinstance(value, list):
        # `skills` is an array in the prompt's output format but a single
        # string on the Vacancy, so a list arrives here legitimately.
        items = [item.strip() for item in value if isinstance(item, str) and item.strip()]
        return "\n".join(items) or None

    return None
