"""Daily vacancy search.

Collects vacancies from the sources listed in the file ``VACANCY_SOURCES``
points at, drops the ones already judged on an earlier run and the ones that
miss the required keywords, asks the LLM how well each remaining one fits the
CV in ``CANDIDATE_PROFILE``, and reports every vacancy scoring above
``VACANCY_MATCH_THRESHOLD``.

Run once::

    python -m app.vacancy_search run

Run every day at ``VACANCY_SEARCH_TIME`` (09:00 unless overridden)::

    python -m app.vacancy_search schedule
"""
