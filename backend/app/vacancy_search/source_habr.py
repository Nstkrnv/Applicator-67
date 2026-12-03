"""career.habr.com: the configured search page's own JSON API.

The page at ``/vacancies?...`` is filled from ``/api/frontend/vacancies`` with
the same query parameters, so the configured URL's query is reused as is.
"""

import logging
from typing import Any
from urllib.parse import parse_qsl, urljoin, urlsplit

import httpx

from app.vacancy_search.models import VacancyLead
from app.vacancy_search.sources_config import SourceConfig
from app.vacancy_search.web import SourceError, Throttle, get

logger = logging.getLogger(__name__)

_API_PATH = "/api/frontend/vacancies"


def api_request(url: str, page: int) -> tuple[str, list[tuple[str, str]]]:
    parts = urlsplit(url)
    if not parts.scheme or not parts.netloc:
        raise SourceError(f"habr url is not absolute: {url}")
    params = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != "page"]
    params.append(("page", str(page)))
    return f"{parts.scheme}://{parts.netloc}{_API_PATH}", params


def parse_item(item: dict[str, Any], base_url: str, source: str) -> VacancyLead | None:
    vacancy_id, href, title = item.get("id"), item.get("href"), item.get("title")
    if not (vacancy_id and href and title):
        return None

    company = (item.get("company") or {}).get("title")
    skills = [skill.get("title") for skill in item.get("skills") or [] if skill.get("title")]
    divisions = [division.get("title") for division in item.get("divisions") or [] if division.get("title")]
    locations = [location.get("title") for location in item.get("locations") or [] if location.get("title")]
    qualification = (item.get("salaryQualification") or {}).get("title")
    salary = (item.get("salary") or {}).get("formatted")

    lines = [
        title,
        company,
        qualification,
        # Only the positive: a "Remote work: no" line would itself satisfy a
        # "remote" keyword and let office-only vacancies through the filter.
        "Remote work: yes" if item.get("remoteWork") else None,
        f"Locations: {', '.join(locations)}" if locations else None,
        f"Specializations: {', '.join(divisions)}" if divisions else None,
        f"Skills: {', '.join(skills)}" if skills else None,
        f"Salary: {salary}" if salary else None,
    ]
    return VacancyLead(
        source=source,
        key=f"habr:{vacancy_id}",
        url=urljoin(base_url, href),
        title=title,
        company=company,
        text="\n".join(line for line in lines if line),
    )


async def collect(source: SourceConfig, client: httpx.AsyncClient, throttle: Throttle) -> list[VacancyLead]:
    assert source.url
    leads: dict[str, VacancyLead] = {}
    for number in range(1, source.max_pages + 1):
        api_url, params = api_request(source.url, number)
        response = await get(client, throttle, api_url, params=params, headers={"Accept": "application/json"})
        try:
            data = response.json()
        except ValueError as error:
            raise SourceError(f"{source.name}: the API did not return JSON") from error

        items = data.get("list") or []
        for item in items:
            lead = parse_item(item, source.url, source.name)
            if lead is not None:
                leads.setdefault(lead.key, lead)

        total_pages = int((data.get("meta") or {}).get("totalPages") or 0)
        logger.info("%s page %d/%d: %d vacancies", source.name, number, total_pages, len(items))
        if not items or number >= total_pages:
            break
    return list(leads.values())
