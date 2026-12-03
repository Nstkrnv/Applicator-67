"""What moves between the stages of a search."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class VacancyLead:
    """One vacancy as a source listed it, before anything has been judged.

    ``key`` is stable across runs, so the state file can tell a vacancy it has
    already judged from a new one. ``text`` is whatever the listing already
    said (title, tags, skills, a remote flag); ``needs_details`` says whether
    the full description still has to be fetched from ``url``.
    """

    source: str
    key: str
    url: str
    title: str
    company: str | None = None
    text: str = ""
    needs_details: bool = True


@dataclass(frozen=True)
class MatchResult:
    """The LLM's verdict on one vacancy against the CV."""

    is_vacancy: bool
    match_percent: int
    summary: str
    matched_skills: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class VacancyMatch:
    """A vacancy that cleared the threshold, ready to be reported."""

    lead: VacancyLead
    result: MatchResult
