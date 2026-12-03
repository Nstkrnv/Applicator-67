"""``python -m app.vacancy_search run|schedule``, from ``backend/``."""

import argparse
import asyncio
import logging
import sys

from app.vacancy_search.scheduler import run_and_report, run_daily


def main() -> None:
    # Vacancies are in Russian; a Windows console defaults to cp1252.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="python -m app.vacancy_search")
    parser.add_argument(
        "command",
        choices=["run", "schedule"],
        help="run: search once now. schedule: search every day at VACANCY_SEARCH_TIME.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # httpx logs every URL at INFO, LinkedIn's included; its errors still show.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    try:
        asyncio.run(run_and_report() if args.command == "run" else run_daily())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
