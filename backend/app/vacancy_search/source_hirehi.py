"""hirehi.ru: server-rendered cards, paged with ``&page=N``."""

import html
import logging
import re
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx

from app.vacancy_search.models import VacancyLead
from app.vacancy_search.sources_config import SourceConfig
from app.vacancy_search.web import Throttle, get, html_to_text

logger = logging.getLogger(__name__)

_CARD = re.compile(r"<a\b(?P<attrs>[^>]*\bclass=\"job-card\"[^>]*)>(?P<body>.*?)</a>", re.S)
_HREF = re.compile(r"\bhref=\"([^\"]+)\"")
_DATA_ID = re.compile(r"\bdata-id=\"(\d+)\"")
_TITLE = re.compile(r"<div class=\"job-title[^\"]*\">(.*?)</div>", re.S)
_COMPANY = re.compile(r"class=\"job-company-name-text\"[^>]*>(.*?)</span>", re.S)
_TAG = re.compile(r"<div class=\"job-tag[^\"]*\">(.*?)</div>", re.S)
_SALARY = re.compile(r"<span class=\"job-salary-value\">(.*?)</span>", re.S)


def page_url(url: str, page: int) -> str:
    """``url`` with its ``page`` parameter set; page 1 is the URL as configured."""
    if page == 1:
        return url
    parts = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != "page"]
    query.append(("page", str(page)))
    return urlunsplit(parts._replace(query=urlencode(query)))


def parse_cards(page: str, base_url: str, source: str) -> list[VacancyLead]:
    leads: list[VacancyLead] = []
    for card in _CARD.finditer(page):
        attrs, body = card.group("attrs"), card.group("body")
        href, vacancy_id = _HREF.search(attrs), _DATA_ID.search(attrs)
        title = _TITLE.search(body)
        if not (href and vacancy_id and title):
            continue

        company = _COMPANY.search(body)
        salary = _SALARY.search(body)
        tags = [html_to_text(tag) for tag in _TAG.findall(body)]
        title_text = html_to_text(title.group(1))
        company_text = html_to_text(company.group(1)) if company else None

        leads.append(
            VacancyLead(
                source=source,
                key=f"hirehi:{vacancy_id.group(1)}",
                url=urljoin(base_url, html.unescape(href.group(1))),
                title=title_text,
                company=company_text,
                text="\n".join(
                    part
                    for part in [
                        title_text,
                        company_text,
                        ", ".join(tags),
                        html_to_text(salary.group(1)) if salary else None,
                    ]
                    if part
                ),
            )
        )
    return leads


async def collect(source: SourceConfig, client: httpx.AsyncClient, throttle: Throttle) -> list[VacancyLead]:
    assert source.url
    seen: dict[str, VacancyLead] = {}
    for number in range(1, source.max_pages + 1):
        url = page_url(source.url, number)
        response = await get(client, throttle, url)
        cards = parse_cards(response.text, url, source.name)
        new = [card for card in cards if card.key not in seen]
        logger.info("%s page %d: %d cards, %d new", source.name, number, len(cards), len(new))
        if not new:
            break
        seen.update((card.key, card) for card in new)
    return list(seen.values())
