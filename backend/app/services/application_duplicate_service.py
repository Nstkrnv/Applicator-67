"""Whether an application is already in the ledger.

Rows are matched on the job, not on the link. The same opening reached from two
boards carries two URLs, and one URL picks up tracking parameters between
visits; what is worth catching is applying twice for the same role at the same
company. So the key is the normalized company and role, and nothing else.

Each half is reduced by its own normalizer -- see
:func:`app.utils.normalization.normalize_company` and
:func:`~app.utils.normalization.normalize_role` -- so the two can be told apart
later without touching this module.

A consequence worth knowing: two genuinely separate openings with the same
title at the same company look like one application here, and the second will
be refused.
"""

import logging
from collections.abc import Callable

from app.schemas.application import ApplicationLogRequest
from app.utils.normalization import normalize_company, normalize_role

logger = logging.getLogger(__name__)

#: The columns the key is built from, each with the normalizer that reduces it.
#: Both have to appear in ``LOG_FIELDS``, or there is nothing in the sheet to
#: compare against.
KEY_NORMALIZERS: dict[str, Callable[[str | None], str]] = {
    "company": normalize_company,
    "role": normalize_role,
}

KEY_FIELDS: tuple[str, ...] = tuple(KEY_NORMALIZERS)


class DuplicateCheckError(RuntimeError):
    """The configured columns cannot support a duplicate check."""


def key_column_indexes(fields: list[str]) -> tuple[int, ...]:
    """Where :data:`KEY_FIELDS` sit in a row built from ``fields``."""
    missing = [field for field in KEY_FIELDS if field not in fields]

    if missing:
        raise DuplicateCheckError(
            f"Duplicate detection needs {list(KEY_FIELDS)} among the ledger's columns, "
            f"and LOG_FIELDS is missing {missing}. Add it, or applications cannot be "
            f"matched against what is already logged."
        )

    return tuple(fields.index(field) for field in KEY_FIELDS)


def application_key(application: ApplicationLogRequest) -> tuple[str, ...] | None:
    """The comparison key for ``application``, or ``None`` if it has none.

    Both halves have to be there. A key with an empty half would match every
    other row that is missing the same half, which is the one way this check
    can do damage -- refusing to log something that was never logged.
    """
    key = tuple(
        normalize(getattr(application, field))
        for field, normalize in KEY_NORMALIZERS.items()
    )
    return key if all(key) else None


def find_duplicate_row(
    application: ApplicationLogRequest,
    rows: list[list[str]],
    fields: list[str],
) -> int | None:
    """The worksheet row already holding ``application``, if there is one.

    ``rows`` are the worksheet's rows in order, starting at row 1, so the
    number that comes back is the one a person would read off the sheet. A
    header among them is compared like any other row and matches nothing: its
    cells hold column names, not a company and a role.
    """
    key = application_key(application)

    if key is None:
        # Unreachable through the endpoint, which refuses such an application
        # in application_service.validate_key_fields. Kept because this
        # function does not get to assume its caller did that: "no key" has to
        # mean "matches nothing", never "matches every half-empty row".
        logger.warning(
            "No duplicate check for %s: %s are needed and one of them is empty.",
            application.url,
            list(KEY_FIELDS),
        )
        return None

    indexes = key_column_indexes(fields)

    for offset, row in enumerate(rows):
        if _row_key(row, indexes) == key:
            return offset + 1

    return None


def _row_key(row: list[str], indexes: tuple[int, ...]) -> tuple[str, ...] | None:
    """The comparison key for a row read back from the sheet.

    Rows are ragged -- Sheets trims trailing empty cells -- so a column may
    simply not be there. As with an application, a half-empty key is no key,
    and ``None`` never equals a real one.
    """
    key = tuple(
        normalize(row[index] if index < len(row) else None)
        for index, normalize in zip(indexes, KEY_NORMALIZERS.values())
    )
    return key if all(key) else None
