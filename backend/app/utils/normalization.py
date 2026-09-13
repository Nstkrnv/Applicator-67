"""Turning free text into something two applications can be compared on.

The same opening spelled "Acme  Ltd." on one board and "ACME Ltd." on another
has to collapse to one key before a duplicate check can see the two as the same
job. That is all :func:`normalize_text` is for -- its output is a comparison
key, never a value to store or to show.

:func:`normalize_cell` is the other direction: what a value looks like once it
is in a spreadsheet cell, where the text is meant to survive intact.
"""

import re
import unicodedata

_RUN_OF_WHITESPACE = re.compile(r"\s+")


def normalize_text(value: str | None) -> str:
    """A comparison key for ``value``: case-folded, whitespace-collapsed.

    Unicode is folded to NFKC first, so a non-breaking space or a full-width
    letter pasted out of a job board matches the plain one typed by hand.

    Anything absent or blank normalizes to ``""``, which callers read as "this
    cannot be compared" rather than as a value that happens to be empty.
    """
    if not value:
        return ""

    folded = unicodedata.normalize("NFKC", value)
    return _RUN_OF_WHITESPACE.sub(" ", folded).strip().casefold()


def normalize_company(value: str | None) -> str:
    """A company name reduced to its comparison key.

    Trimmed, lowercased, and with runs of whitespace collapsed to one space.
    """
    return normalize_text(value)


def normalize_role(value: str | None) -> str:
    """A job title reduced to its comparison key.

    The same rules as :func:`normalize_company` today. The two are separate
    functions because the rules are separate questions: stripping "Ltd" or
    "GmbH" would be right for a company and wrong for a role, and stripping a
    seniority prefix the other way about. Splitting them later should not mean
    finding every call site first.
    """
    return normalize_text(value)


def normalize_cell(value: object) -> str:
    """``value`` as it goes into a spreadsheet cell.

    The opposite of :func:`normalize_text`: case, punctuation and the line
    breaks inside a description all survive. This only settles what an absent
    value looks like -- an empty cell, never the word "None" -- and trims the
    edges.
    """
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    return str(value)
