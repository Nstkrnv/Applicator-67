"""Request and response bodies for ``POST /parser``.

The extension parses the page itself and only asks the model for what its
deterministic parsers could not resolve, so the request carries the page as
well as the question: the URL, the cleaned page text, what was already parsed,
and which fields are still missing.
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.vacancy import Vacancy

#: Fields the model may be asked to resolve. ``url`` is deliberately absent:
#: it comes from the address bar, and nothing the model says can improve on
#: that.
RESOLVABLE_FIELDS: tuple[str, ...] = ("company", "role", "location", "description", "skills")


class ParserRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    url: str = Field(min_length=1)
    page_text: str = Field(alias="pageText", min_length=1)
    parsed_vacancy: Vacancy = Field(alias="parsedVacancy")
    missing_fields: list[str] = Field(alias="missingFields", min_length=1)

    @field_validator("missing_fields")
    @classmethod
    def _resolvable_and_unique(cls, fields: list[str]) -> list[str]:
        if "url" in fields:
            raise ValueError(
                "url cannot be requested: it comes from the browser, never from the model."
            )

        unknown = [field for field in fields if field not in RESOLVABLE_FIELDS]
        if unknown:
            raise ValueError(
                f"unknown field(s) {unknown}; expected any of {list(RESOLVABLE_FIELDS)}"
            )

        # Order is kept so the prompt lists them the way the caller asked.
        deduplicated = list(dict.fromkeys(fields))
        return deduplicated


class ParserResponse(BaseModel):
    """Only the requested fields appear.

    The route serialises with ``response_model_exclude_unset``, so a field the
    caller did not ask about is absent rather than null, while one that was
    asked about but could not be resolved is present and null.
    """

    company: str | None = None
    role: str | None = None
    location: str | None = None
    description: str | None = None
    skills: str | None = None
