"""Runs the search every day at ``VACANCY_SEARCH_TIME``, local time.

A long-running process: it does nothing while the machine sleeps or the
process is stopped. A run missed that way is not made up; the next one happens
at the next scheduled time. For a run that survives reboots, schedule
``python -m app.vacancy_search run`` with the OS scheduler instead (README).
"""

import asyncio
import logging
from datetime import datetime, time, timedelta

from app.config.settings import get_settings
from app.vacancy_search.runner import format_report, run_search

logger = logging.getLogger(__name__)

#: Longest single sleep. Short, so a clock change or a wake from sleep is noticed.
_TICK_SECONDS = 60.0


def parse_time(value: str) -> time:
    try:
        return datetime.strptime(value.strip(), "%H:%M").time()
    except ValueError as error:
        raise ValueError(f"VACANCY_SEARCH_TIME must be HH:MM, got {value!r}") from error


def next_run_at(now: datetime, at: time) -> datetime:
    candidate = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


async def run_and_report() -> None:
    threshold = get_settings().VACANCY_MATCH_THRESHOLD
    try:
        matches = await run_search()
    except Exception:
        # The schedule outlives a failed run; tomorrow's may succeed.
        logger.exception("Vacancy search failed")
        return
    print(format_report(matches, threshold, datetime.now()), flush=True)


async def run_daily() -> None:
    at = parse_time(get_settings().VACANCY_SEARCH_TIME)
    while True:
        target = next_run_at(datetime.now(), at)
        logger.info("Next vacancy search at %s", target.strftime("%Y-%m-%d %H:%M"))
        while (remaining := (target - datetime.now()).total_seconds()) > 0:
            await asyncio.sleep(min(remaining, _TICK_SECONDS))
        await run_and_report()
