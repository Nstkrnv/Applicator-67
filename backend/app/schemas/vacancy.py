"""The vacancy as the extension sends it.

Mirrors ``extension/src/models/Vacancy.ts``: every parsed field is nullable
because a parser may fail to resolve it, except ``url``, which comes from the
browser and is always present.
"""

from pydantic import BaseModel, ConfigDict, Field


class Vacancy(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    company: str | None = None
    role: str | None = None
    location: str | None = None
    description: str | None = None
    skills: str | None = None
    url: str = Field(min_length=1)
