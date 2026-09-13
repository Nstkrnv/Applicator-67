"""Logging an application: the request in, a row in the ledger out.

The shape of that row is not decided here. ``LOG_FIELDS`` names the columns and
their order, and this module's only say in the matter is refusing a name no
application can fill.
"""

import logging
from datetime import datetime, timezone

from app.clients.google_sheets_client import append_row, get_rows
from app.config.config_files import ConfigFileError, load_log_fields, path_for
from app.schemas.application import (
    LOGGABLE_FIELDS,
    ApplicationLogRequest,
    ApplicationLogResponse,
)
from app.services.application_duplicate_service import KEY_FIELDS, find_duplicate_row
from app.utils.normalization import normalize_cell

logger = logging.getLogger(__name__)


class ApplicationRequestError(ValueError):
    """The application cannot be logged as it stands."""


def validate_key_fields(application: ApplicationLogRequest) -> None:
    """Refuse an application the ledger could not tell apart from another.

    The ledger is keyed on company and role, so one missing either cannot be
    checked against what is already logged, and cannot be found again after it
    is written. Both are on the vacancy the panel is showing, so a request
    without them is one the panel should have caught -- worth saying so rather
    than writing a row nobody can use.
    """
    missing = [
        field for field in KEY_FIELDS if not (getattr(application, field) or "").strip()
    ]

    if missing:
        # The panel shows this verbatim, so it is written for a person rather
        # than printed as a list.
        raise ApplicationRequestError(
            f"{' and '.join(missing).capitalize()} must be filled in before an application "
            f"can be logged. The ledger is keyed on company and role, so without both there "
            f"is no way to detect a duplicate or to find the entry again."
        )


def log_columns() -> list[str]:
    """``LOG_FIELDS``, checked against what an application actually carries."""
    fields = load_log_fields()
    unknown = [field for field in fields if field not in LOGGABLE_FIELDS]

    if unknown:
        raise ConfigFileError(
            f"LOG_FIELDS ({path_for('LOG_FIELDS')}) names {unknown}, which an application "
            f"does not carry. The columns available are {list(LOGGABLE_FIELDS)}."
        )

    return fields


def applied_at(application: ApplicationLogRequest) -> str:
    """When the application was made, as text.

    The extension may send its own timestamp -- it knows when the button was
    pressed, which is not quite when the request arrived. Failing that, the
    moment of logging is close enough and is always there.
    """
    moment = application.applied_at or datetime.now(timezone.utc)
    return moment.isoformat(timespec="seconds")


def build_row(application: ApplicationLogRequest, fields: list[str]) -> list[str]:
    """One cell per configured column, in the configured order."""
    values = application.model_dump(by_alias=True)
    values["appliedAt"] = applied_at(application)

    return [normalize_cell(values.get(field)) for field in fields]


async def log_application(application: ApplicationLogRequest) -> ApplicationLogResponse:
    """Append ``application`` to the ledger, unless it is already there."""
    fields = log_columns()
    validate_key_fields(application)

    rows = await get_rows()

    # Every row is compared, the header included. Telling a header apart from
    # an application would need the heading text to equal the configured column
    # names, which a ledger headed "Applied at | Company | Role" never does --
    # and there is nothing to gain by it: a heading matches no application, and
    # where the write lands is Sheets' decision, not ours.
    duplicate_row = find_duplicate_row(application, rows, fields)

    if duplicate_row is not None:
        logger.info(
            "Not logging %r at %r: already in row %d",
            application.role,
            application.company,
            duplicate_row,
        )
        return ApplicationLogResponse(
            logged=False, duplicate=True, row=duplicate_row, columns=fields
        )

    if not rows:
        # An empty ledger gets its header before its first application, so the
        # columns can be read off the sheet and not only out of config/.
        await append_row(fields)

    row = await append_row(build_row(application, fields))
    logger.info(
        "Logged %r at %r (%s) in row %s",
        application.role,
        application.company,
        application.url,
        row,
    )

    return ApplicationLogResponse(logged=True, duplicate=False, row=row, columns=fields)
