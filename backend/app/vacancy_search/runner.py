"""One search: every source, every new vacancy, one verdict each."""

import json
import logging
from dataclasses import replace
from datetime import datetime
from typing import Awaitable, Callable

import httpx

from app.clients.llm_client import LlmError
from app.config.config_files import load_candidate_profile, path_for
from app.config.settings import get_settings
from app.vacancy_search import source_habr, source_hirehi, source_linkedin
from app.vacancy_search.matcher import evaluate
from app.vacancy_search.models import VacancyLead, VacancyMatch
from app.vacancy_search.sources_config import SourceConfig, load_vacancy_sources
from app.vacancy_search.state import SeenStore
from app.vacancy_search.web import SourceError, Throttle, description_from_page, get, new_client

logger = logging.getLogger(__name__)

Collector = Callable[[SourceConfig, httpx.AsyncClient, Throttle], Awaitable[list[VacancyLead]]]

COLLECTORS: dict[str, Collector] = {
    "hirehi": source_hirehi.collect,
    "habr": source_habr.collect,
    "linkedin_posts": source_linkedin.collect,
}


def matches_keywords(text: str, groups: list[list[str]]) -> bool:
    """Every group has at least one of its words in ``text``, ignoring case."""
    folded = text.casefold()
    return all(any(word.casefold() in folded for word in group) for group in groups)


async def with_details(lead: VacancyLead, client: httpx.AsyncClient, throttle: Throttle) -> VacancyLead:
    if not lead.needs_details:
        return lead
    response = await get(client, throttle, lead.url)
    description = description_from_page(response.text)
    return replace(lead, text=f"{lead.text}\n\n{description}".strip(), needs_details=False)


async def run_search() -> list[VacancyMatch]:
    settings = get_settings()
    config = load_vacancy_sources()
    candidate_profile = load_candidate_profile()
    store = SeenStore.load(path_for("VACANCY_SEARCH_STATE"))
    threshold = settings.VACANCY_MATCH_THRESHOLD

    matches: list[VacancyMatch] = []
    counts = {"listed": 0, "new": 0, "filtered": 0, "judged": 0, "failed": 0}

    async with new_client() as client:
        throttle = Throttle(config.request_delay_seconds)

        for source in config.sources:
            if not source.enabled:
                continue
            try:
                leads = await COLLECTORS[source.type](source, client, throttle)
            except (SourceError, httpx.HTTPError) as error:
                logger.error("Skipping %s: %s", source.name, error)
                continue

            counts["listed"] += len(leads)
            for lead in leads:
                if lead.key in store:
                    continue
                counts["new"] += 1

                try:
                    vacancy = await with_details(lead, client, throttle)
                except httpx.HTTPError as error:
                    # Not marked seen: it is tried again on the next run.
                    logger.warning("Could not open %s: %s", lead.url, error)
                    counts["failed"] += 1
                    continue

                if not matches_keywords(vacancy.text, config.required_keywords):
                    store.add(lead.key)
                    counts["filtered"] += 1
                    continue

                try:
                    result = await evaluate(vacancy, candidate_profile)
                except LlmError as error:
                    logger.warning("Could not judge %s: %s", lead.url, error)
                    counts["failed"] += 1
                    continue

                store.add(lead.key)
                counts["judged"] += 1
                if result.is_vacancy and result.match_percent > threshold:
                    matches.append(VacancyMatch(lead=vacancy, result=result))

            # After every source, so a crash later keeps what was paid for.
            store.save()

    store.prune()
    store.save()
    logger.info("Search done: %s, %d above %d%%", counts, len(matches), threshold)

    matches.sort(key=lambda match: match.result.match_percent, reverse=True)
    if matches:
        append_matches(matches)
    return matches


def append_matches(matches: list[VacancyMatch]) -> None:
    path = path_for("VACANCY_MATCHES")
    found_at = datetime.now().astimezone().isoformat(timespec="seconds")
    with path.open("a", encoding="utf-8") as file:
        for match in matches:
            file.write(
                json.dumps(
                    {
                        "foundAt": found_at,
                        "source": match.lead.source,
                        "title": match.lead.title,
                        "company": match.lead.company,
                        "url": match.lead.url,
                        "matchPercent": match.result.match_percent,
                        "summary": match.result.summary,
                        "matchedSkills": match.result.matched_skills,
                        "gaps": match.result.gaps,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )


def format_report(matches: list[VacancyMatch], threshold: int, when: datetime) -> str:
    day = f"{when:%b} {when.day}, {when.year}"
    if not matches:
        return f"Vacancy search, {day}: no new vacancy matched the CV above {threshold}%."

    lines = [f"Vacancy search, {day}: {len(matches)} new vacancies matched the CV above {threshold}%.", ""]
    for match in matches:
        lead, result = match.lead, match.result
        heading = f"[{result.match_percent}%] {lead.title}"
        if lead.company:
            heading += f" ({lead.company})"
        lines.append(f"{heading}  <{lead.source}>")
        lines.append(f"    {lead.url}")
        if result.summary:
            lines.append(f"    {result.summary}")
        if result.gaps:
            lines.append(f"    Gaps: {', '.join(result.gaps)}")
        lines.append("")
    return "\n".join(lines).rstrip()
