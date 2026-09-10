"""Response body for ``POST /cover-letter``."""

from pydantic import BaseModel, ConfigDict, Field


class CoverLetterResponse(BaseModel):
    # The extension is TypeScript, so the wire format is camelCase; the alias
    # keeps the Python attribute snake_case. FastAPI serializes by alias.
    model_config = ConfigDict(populate_by_name=True)

    cover_letter: str = Field(alias="coverLetter")
