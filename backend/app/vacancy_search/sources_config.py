"""Reads and validates the resources file named by ``VACANCY_SOURCES``."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.config.config_files import ConfigFileError, path_for, read_json

SourceType = Literal["hirehi", "habr", "linkedin_posts"]


class SourceConfig(BaseModel):
    """One entry of ``sources``."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    name: str = Field(min_length=1)
    type: SourceType
    enabled: bool = True

    # hirehi, habr: the search page exactly as it is opened in a browser.
    url: str | None = None
    max_pages: int = Field(1, alias="maxPages", ge=1, le=20)

    # linkedin_posts
    keywords: str | None = None
    date_posted: Literal["past-24h", "past-week", "past-month"] = Field(
        "past-24h", alias="datePosted"
    )
    max_results: int = Field(30, alias="maxResults", ge=1, le=200)
    query_id: str | None = Field(None, alias="queryId")

    @model_validator(mode="after")
    def _fields_for_type(self) -> "SourceConfig":
        if self.type in ("hirehi", "habr"):
            if not (self.url or "").strip():
                raise ValueError(f"source {self.name!r} of type {self.type} needs a url")
        elif self.type == "linkedin_posts":
            missing = [
                key
                for key, value in (("keywords", self.keywords), ("queryId", self.query_id))
                if not (value or "").strip()
            ]
            if missing:
                raise ValueError(f"source {self.name!r} of type linkedin_posts needs {missing}")
        return self


class VacancySourcesConfig(BaseModel):
    """The whole resources file."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    #: Every group must have at least one of its words in the vacancy text,
    #: case-insensitively. ``[["java"], ["remote", "удалён"]]`` reads
    #: "java AND (remote OR удалён)".
    required_keywords: list[list[str]] = Field(default_factory=list, alias="requiredKeywords")
    #: Pause between two requests to the same run's sites, in seconds.
    request_delay_seconds: float = Field(1.0, alias="requestDelaySeconds", ge=0, le=60)
    sources: list[SourceConfig] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_names(self) -> "VacancySourcesConfig":
        names = [source.name for source in self.sources]
        repeated = sorted({name for name in names if names.count(name) > 1})
        if repeated:
            raise ValueError(f"source names must be unique; repeated: {repeated}")
        if any(not group for group in self.required_keywords):
            raise ValueError("requiredKeywords contains an empty group")
        return self


def load_vacancy_sources() -> VacancySourcesConfig:
    raw = read_json("VACANCY_SOURCES")
    try:
        return VacancySourcesConfig.model_validate(raw)
    except ValidationError as error:
        raise ConfigFileError(
            f"VACANCY_SOURCES ({path_for('VACANCY_SOURCES')}) is not valid: {error}"
        ) from error
