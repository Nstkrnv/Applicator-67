"""HTTP and HTML helpers shared by the sources."""

import asyncio
import html
import json
import re
import time
from typing import Any

import httpx

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

#: Longest description handed to the LLM. Postings past this are padding.
MAX_DESCRIPTION_CHARS = 12_000


class SourceError(RuntimeError):
    """A source could not be searched; the run goes on with the others."""


def new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "ru,en;q=0.8"},
    )


class Throttle:
    """Keeps at least ``delay`` seconds between two requests."""

    def __init__(self, delay: float) -> None:
        self._delay = delay
        self._last = 0.0

    async def wait(self) -> None:
        gap = self._last + self._delay - time.monotonic()
        if gap > 0:
            await asyncio.sleep(gap)
        self._last = time.monotonic()


async def get(client: httpx.AsyncClient, throttle: Throttle, url: str, **kwargs: Any) -> httpx.Response:
    await throttle.wait()
    response = await client.get(url, **kwargs)
    response.raise_for_status()
    return response


_LD_JSON = re.compile(
    r"<script\b[^>]*type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", re.S | re.I
)
_META_DESCRIPTION = re.compile(
    r"<meta\s+(?:name|property)=[\"'](?:og:)?description[\"']\s+content=[\"']([^\"']*)", re.I
)
_BLOCK_END = re.compile(r"<\s*(?:br\s*/?|/p|/li|/h\d|/div)\s*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_SPACES = re.compile(r"[ \t\r\f\v]+")
_BLANK_LINES = re.compile(r"\n\s*\n+")


def html_to_text(fragment: str) -> str:
    """Plain text of an HTML fragment, keeping paragraph breaks."""
    text = _BLOCK_END.sub("\n", fragment)
    text = html.unescape(_TAG.sub(" ", text))
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _BLANK_LINES.sub("\n\n", text).strip()


def job_posting(page: str) -> dict[str, Any] | None:
    """The first schema.org ``JobPosting`` in the page's JSON-LD, if any."""
    for block in _LD_JSON.findall(page):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        for candidate in _walk(data):
            kind = candidate.get("@type")
            if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
                return candidate
    return None


def _walk(data: Any):
    if isinstance(data, list):
        for item in data:
            yield from _walk(item)
    elif isinstance(data, dict):
        yield data
        yield from _walk(data.get("@graph", []))


def description_from_page(page: str) -> str:
    """The vacancy's full description, from JSON-LD or, failing that, the meta tag."""
    posting = job_posting(page)
    if posting is not None:
        parts = [html_to_text(str(posting.get("description") or ""))]
        location_type = posting.get("jobLocationType")
        if location_type:
            parts.append(f"jobLocationType: {location_type}")
        organization = posting.get("hiringOrganization")
        if isinstance(organization, dict) and organization.get("name"):
            parts.append(f"hiringOrganization: {organization['name']}")
        text = "\n\n".join(part for part in parts if part)
        if text:
            return text[:MAX_DESCRIPTION_CHARS]

    meta = _META_DESCRIPTION.search(page)
    return html.unescape(meta.group(1)).strip() if meta else ""
