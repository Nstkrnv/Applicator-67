"""Builds the prompt for the fallback vacancy parser.

The file named by ``PARSER_PROMPT`` in ``config/.env`` states the rules and
names two of its inputs, ``missingFields`` and ``pageContent``. This module
supplies those, plus the ``url`` and the ``parsedVacancy`` the extension already
resolved, so the labels here have to keep matching the wording of that file.

The output contract at the end is restated in code on purpose. The rules file is
user-owned and may be reworded; the four guarantees the caller depends on --
requested fields only, evidence from the supplied text only, null when unknown,
nothing invented -- must survive that.
"""

import json
from typing import Any

from app.schemas.vacancy import Vacancy

_URL_LABEL = "url"
_PAGE_CONTENT_LABEL = "pageContent"
_PARSED_VACANCY_LABEL = "parsedVacancy"
_MISSING_FIELDS_LABEL = "missingFields"

#: A vacancy page can carry hundreds of kilobytes of navigation and boilerplate.
#: Postings put the substance near the top, so the tail is what gets dropped.
MAX_PAGE_TEXT_CHARS = 24_000

_TRUNCATION_NOTE = "\n\n[page text truncated]"


def build_parser_prompt(
    parser_prompt: str,
    url: str,
    page_text: str,
    parsed_vacancy: Vacancy,
    missing_fields: list[str],
) -> str:
    """Combine the configured rules with the page and the question."""
    return "\n\n".join(
        [
            parser_prompt.strip(),
            f"{_MISSING_FIELDS_LABEL}:",
            _as_json(missing_fields),
            f"{_URL_LABEL}:",
            url,
            f"{_PARSED_VACANCY_LABEL}:",
            _as_json(_already_resolved(parsed_vacancy)),
            f"{_PAGE_CONTENT_LABEL}:",
            _truncate(page_text),
            _output_contract(missing_fields),
        ]
    )


def _already_resolved(vacancy: Vacancy) -> dict[str, Any]:
    """What the deterministic parsers found, empty fields dropped.

    Context, not something to revise: a resolved field is never overwritten by
    the fallback, so showing it as ``null`` would only invite the model to fill
    a gap that is not there.
    """
    return {
        field: value
        for field, value in vacancy.model_dump().items()
        if value is not None and str(value).strip()
    }


def _truncate(page_text: str) -> str:
    if len(page_text) <= MAX_PAGE_TEXT_CHARS:
        return page_text

    return page_text[:MAX_PAGE_TEXT_CHARS] + _TRUNCATION_NOTE


def _output_contract(missing_fields: list[str]) -> str:
    keys = ", ".join(f'"{field}"' for field in missing_fields)

    return (
        "OUTPUT CONTRACT (overrides anything above that conflicts with it):\n"
        f"* Return ONLY valid JSON, an object with exactly these keys: {keys}.\n"
        "* Resolve a field only from evidence in the pageContent above. The url is "
        "an identifier, not a source, and you cannot open it.\n"
        "* Return null for any field the pageContent does not support.\n"
        "* Never invent, infer or guess a value, and never carry one over from an "
        "example.\n"
        "* No prose, no markdown, no code fences, no extra keys."
    )


def _as_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)
