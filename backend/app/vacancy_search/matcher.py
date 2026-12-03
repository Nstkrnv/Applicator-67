"""Asks the LLM how well one vacancy fits the CV."""

import json
import logging
import re
from typing import Any

from app.clients.llm_client import LlmError, generate_text
from app.vacancy_search.models import MatchResult, VacancyLead

logger = logging.getLogger(__name__)

#: Room for the JSON answer, and for reasoning on models that count it here.
MAX_TOKENS = 1_500

_INSTRUCTIONS = """\
You are screening job vacancies for one candidate. Compare the vacancy with the \
candidate's CV and estimate how well the candidate fits it.

Rules:
- matchPercent is an integer from 0 to 100: how much of what the vacancy requires \
(tech stack, seniority, years of experience, domain, spoken languages, work format) \
the CV covers. Must-have requirements weigh more than nice-to-have ones.
- Judge from the two inputs only. Do not credit the candidate with skills or \
experience the CV does not state.
- The candidate is looking for remote work. A vacancy that requires office \
presence or relocation scores lower.
- The text may be a LinkedIn post. If it is not an open job vacancy (for example a \
job seeker's post, a course advert, or a discussion), set isVacancy to false and \
matchPercent to 0.
- summary is one or two sentences in English on why the score is what it is.
- matchedSkills lists the vacancy's requirements the CV covers; gaps lists the ones \
it does not. Keep each item short.

Reply with one JSON object and nothing else, in exactly this shape:
{"isVacancy": true, "matchPercent": 0, "summary": "", "matchedSkills": [], "gaps": []}"""


class MatchParseError(LlmError):
    """The model answered, but not with the JSON object asked for."""


def build_match_prompt(lead: VacancyLead, candidate_profile: dict[str, Any]) -> str:
    vacancy = {
        "source": lead.source,
        "title": lead.title,
        "company": lead.company,
        "url": lead.url,
        "text": lead.text,
    }
    return "\n\n".join(
        [
            _INSTRUCTIONS,
            "candidateProfile:",
            json.dumps(candidate_profile, indent=2, ensure_ascii=False),
            "vacancy:",
            json.dumps({key: value for key, value in vacancy.items() if value}, indent=2, ensure_ascii=False),
        ]
    )


def parse_match(answer: str) -> MatchResult:
    match = re.search(r"\{.*\}", answer, re.S)
    if match is None:
        raise MatchParseError(f"no JSON object in the answer: {answer[:200]!r}")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as error:
        raise MatchParseError(f"invalid JSON in the answer: {error}") from error

    try:
        percent = int(round(float(data.get("matchPercent"))))
    except (TypeError, ValueError) as error:
        raise MatchParseError(f"matchPercent is not a number: {data.get('matchPercent')!r}") from error

    is_vacancy = data.get("isVacancy") is not False
    return MatchResult(
        is_vacancy=is_vacancy,
        match_percent=max(0, min(100, percent)) if is_vacancy else 0,
        summary=str(data.get("summary") or "").strip(),
        matched_skills=_strings(data.get("matchedSkills")),
        gaps=_strings(data.get("gaps")),
    )


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


async def evaluate(lead: VacancyLead, candidate_profile: dict[str, Any]) -> MatchResult:
    prompt = build_match_prompt(lead, candidate_profile)
    answer = await generate_text(prompt, json_mode=True, max_tokens=MAX_TOKENS)
    result = parse_match(answer)
    logger.info("%s: %d%% %r", lead.key, result.match_percent, lead.title)
    return result
