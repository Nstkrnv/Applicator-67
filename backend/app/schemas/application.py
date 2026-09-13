"""Request and response bodies for ``POST /log-application``.

The request is the vacancy the panel is showing plus the two things only the
act of applying produces: the cover letter that was sent, and when it was sent.
Every field but ``url`` may be absent, exactly as on
:class:`~app.schemas.vacancy.Vacancy` -- a parser may have failed to resolve it,
and a half-known application is still worth having in the ledger.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ApplicationLogRequest(BaseModel):
    # The extension is TypeScript, so the wire format is camelCase; the aliases
    # keep the Python attributes snake_case.
    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    company: str | None = None
    role: str | None = None
    location: str | None = None
    description: str | None = None
    skills: str | None = None
    url: str = Field(min_length=1)
    cover_letter: str | None = Field(default=None, alias="coverLetter")

    #: When the application was made. The extension may send its own moment;
    #: when it does not, the service fills in the one it logged at.
    applied_at: datetime | None = Field(default=None, alias="appliedAt")


#: Every column name ``LOG_FIELDS`` may use, taken from the request itself so
#: the two cannot drift. A name in that file outside this set is a typo, and
#: ``application_service.log_columns`` says so rather than writing a blank cell.
LOGGABLE_FIELDS: tuple[str, ...] = tuple(
    field.alias or name for name, field in ApplicationLogRequest.model_fields.items()
)


class ApplicationLogResponse(BaseModel):
    """What became of the application.

    ``row`` is where it sits in the worksheet either way: the row just written,
    or the row that already held it. ``None`` only when Sheets accepted the
    append without saying where it landed.
    """

    logged: bool
    duplicate: bool
    row: int | None = None

    #: The columns as configured, in the order they were written. Echoed back
    #: so a surprising row in the sheet can be explained without opening
    #: ``config/``.
    columns: list[str]
