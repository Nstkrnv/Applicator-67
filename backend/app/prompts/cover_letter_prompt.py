"""Builds the single prompt string sent to the model.

The prompt files matched by ``COVER_LETTER_PROMPT`` in ``config/.env`` -- one
per locale -- tell the model it will receive two named inputs,
``candidateProfile`` and ``vacancy``. This module is what actually supplies
them, so the labels below have to keep matching the wording of every one of
those files. The labels stay English in all of them: they name the JSON the
model is being handed, not anything it writes.
"""

import json
from typing import Any

from app.schemas.vacancy import Vacancy

_CANDIDATE_PROFILE_LABEL = "candidateProfile"
_VACANCY_LABEL = "vacancy"


def build_cover_letter_prompt(
    vacancy: Vacancy,
    candidate_profile: dict[str, Any],
    cover_letter_rules: str,
) -> str:
    """Combine the rules, the candidate profile and the vacancy into one prompt."""
    return "\n\n".join(
        [
            cover_letter_rules.strip(),
            f"{_CANDIDATE_PROFILE_LABEL}:",
            _as_json(candidate_profile),
            f"{_VACANCY_LABEL}:",
            _as_json(_vacancy_payload(vacancy)),
        ]
    )


def _vacancy_payload(vacancy: Vacancy) -> dict[str, Any]:
    """Drop fields the parser could not resolve.

    A field the model never sees is better than one it sees as ``null``: the
    rules forbid inventing detail, and an explicit null invites a sentence
    apologizing for the gap.
    """
    return {
        field: value
        for field, value in vacancy.model_dump().items()
        if value is not None and str(value).strip()
    }


def _as_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)
