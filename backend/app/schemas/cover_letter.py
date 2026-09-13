"""Response bodies for the cover-letter routes."""

from pydantic import BaseModel, ConfigDict, Field


class CoverLetterResponse(BaseModel):
    # The extension is TypeScript, so the wire format is camelCase; the alias
    # keeps the Python attribute snake_case. FastAPI serializes by alias.
    model_config = ConfigDict(populate_by_name=True)

    cover_letter: str = Field(alias="coverLetter")


class CoverLetterLocalesResponse(BaseModel):
    """The locales ``config/`` currently holds a prompt for, sorted.

    The extension renders one button per entry and sends the entry back
    verbatim, so this list is the only place either side learns that a language
    exists.
    """

    locales: list[str]
