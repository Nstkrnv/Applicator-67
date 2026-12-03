"""LinkedIn feed posts, through the logged-in session's own search API.

LinkedIn has no public API for searching posts. This calls the internal
``voyager`` GraphQL endpoint the website itself uses, authenticated with the
``li_at`` and ``JSESSIONID`` cookies from ``config/.env``. Three things follow:

- Automated access is against LinkedIn's User Agreement, and the account the
  cookies belong to may be restricted for it. Keep ``maxResults`` low.
- The endpoint is undocumented. ``queryId`` in the resources file changes when
  LinkedIn redeploys; when the search starts failing with HTTP 400 or 404, open
  a content search in the browser's dev tools, find the request to
  ``voyager/api/graphql?...queryId=voyagerSearchDashClusters.<hash>`` and copy
  the new value.
- The cookies expire. A 401, 403 or a redirect to the login page means fresh
  ones have to be copied from the browser.

The cookies are sent to linkedin.com only and are never logged.
"""

import logging
import re
from typing import Any
from urllib.parse import quote

import httpx

from app.config.settings import get_settings
from app.vacancy_search.models import VacancyLead
from app.vacancy_search.sources_config import SourceConfig
from app.vacancy_search.web import MAX_DESCRIPTION_CHARS, USER_AGENT, SourceError, Throttle

logger = logging.getLogger(__name__)

_API = "https://www.linkedin.com/voyager/api/graphql"
_PAGE_SIZE = 10
_ACTIVITY = re.compile(r"urn:li:activity:(\d+)")


def search_url(keywords: str, date_posted: str, start: int, query_id: str) -> str:
    """The GraphQL search URL. Rest.li syntax, so it is assembled by hand."""
    variables = (
        f"(start:{start},origin:FACETED_SEARCH,"
        f"query:(keywords:{quote(keywords, safe='')},flagshipSearchIntent:SEARCH_SRP,"
        f"queryParameters:List((key:datePosted,value:List({date_posted})),"
        f"(key:resultType,value:List(CONTENT))),"
        f"includeFiltersInResponse:false))"
    )
    return f"{_API}?variables={variables}&queryId={quote(query_id, safe='.')}"


def _session_headers() -> dict[str, str]:
    settings = get_settings()
    li_at = settings.LINKEDIN_LI_AT.strip()
    jsessionid = settings.LINKEDIN_JSESSIONID.strip().strip('"')
    if not li_at or not jsessionid:
        raise SourceError(
            "LINKEDIN_LI_AT and LINKEDIN_JSESSIONID must both be set in config/.env "
            "for linkedin_posts sources (copy the cookie values from a logged-in browser)."
        )
    return {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.linkedin.normalized+json+2.1",
        "x-restli-protocol-version": "2.0.0",
        "x-li-lang": "en_US",
        "csrf-token": jsessionid,
        "Cookie": f'li_at={li_at}; JSESSIONID="{jsessionid}"',
    }


def _text(value: Any) -> str:
    return str(value.get("text") or "").strip() if isinstance(value, dict) else ""


def parse_posts(data: dict[str, Any], source: str) -> list[VacancyLead]:
    """Posts found in a normalized voyager response's ``included`` list."""
    leads: list[VacancyLead] = []
    for entity in data.get("included") or []:
        if not isinstance(entity, dict):
            continue
        body = _text(entity.get("summary"))
        url = str(entity.get("navigationUrl") or "").strip()
        if not body or not url.startswith("https://"):
            continue

        urn = " ".join(str(entity.get(key) or "") for key in ("trackingUrn", "entityUrn")) + " " + url
        activity = _ACTIVITY.search(urn)
        author = _text(entity.get("title")) or None
        leads.append(
            VacancyLead(
                source=source,
                key=f"linkedin:{activity.group(1)}" if activity else f"linkedin:{url.split('?')[0]}",
                url=url,
                title=(body.splitlines()[0][:120] if body else "LinkedIn post"),
                company=author,
                text=f"LinkedIn post by {author or 'unknown author'}:\n\n{body[:MAX_DESCRIPTION_CHARS]}",
                needs_details=False,
            )
        )
    return leads


async def collect(source: SourceConfig, client: httpx.AsyncClient, throttle: Throttle) -> list[VacancyLead]:
    assert source.keywords and source.query_id
    headers = _session_headers()
    leads: dict[str, VacancyLead] = {}

    for start in range(0, source.max_results, _PAGE_SIZE):
        await throttle.wait()
        url = search_url(source.keywords, source.date_posted, start, source.query_id)
        response = await client.get(url, headers=headers, follow_redirects=False)

        if response.is_redirect or response.status_code in (401, 403):
            raise SourceError(
                f"{source.name}: LinkedIn rejected the session (HTTP {response.status_code}). "
                f"LINKEDIN_LI_AT / LINKEDIN_JSESSIONID have probably expired; copy fresh values "
                f"from a logged-in browser."
            )
        if response.status_code in (400, 404):
            raise SourceError(
                f"{source.name}: LinkedIn did not accept the search (HTTP {response.status_code}). "
                f"The queryId in the resources file is probably outdated."
            )
        if response.status_code == 429:
            raise SourceError(f"{source.name}: LinkedIn is rate-limiting this session (HTTP 429).")
        response.raise_for_status()

        try:
            page = parse_posts(response.json(), source.name)
        except ValueError as error:
            raise SourceError(f"{source.name}: LinkedIn did not return JSON") from error

        new = [lead for lead in page if lead.key not in leads]
        logger.info("%s from %d: %d posts, %d new", source.name, start, len(page), len(new))
        if not new:
            break
        leads.update((lead.key, lead) for lead in new)

    return list(leads.values())[: source.max_results]
