"""Offline tests for the vacancy search. No network, no LLM."""

import json
from datetime import date, datetime, time

import pytest

from app.config.config_files import ConfigFileError
from app.config.settings import get_settings
from app.vacancy_search import runner
from app.vacancy_search.matcher import MatchParseError, build_match_prompt, parse_match
from app.vacancy_search.models import MatchResult, VacancyLead, VacancyMatch
from app.vacancy_search.runner import format_report, matches_keywords
from app.vacancy_search.scheduler import next_run_at, parse_time
from app.vacancy_search.source_habr import api_request, parse_item
from app.vacancy_search.source_hirehi import page_url, parse_cards
from app.vacancy_search.source_linkedin import parse_posts, search_url
from app.vacancy_search.sources_config import VacancySourcesConfig, load_vacancy_sources
from app.vacancy_search.state import SeenStore
from app.vacancy_search.web import description_from_page, html_to_text

HIREHI_CARD = """
<a class="job-card"
   href="/development/java-developer-in-high-load-systems-331253"
   data-id="331253" data-category="development">
    <div class="job-card-header">
        <div class="job-company-info"><div class="job-company-name"><span class="job-company-name-text" title="Техинвест">Техинвест</span></div></div>
    </div>
    <div class="job-card-body">
        <div class="job-title">java developer in high-load systems</div>
        <div class="job-salary"><span class="job-salary-value">зп не указана</span></div>
        <div class="job-tags">
            <div class="job-tag job-level">senior</div>
            <div class="job-tag job-format format-remote">удалённо</div>
        </div>
    </div>
</a>
"""

HABR_ITEM = {
    "id": 1000170300,
    "href": "/vacancies/1000170300",
    "title": "Java Developer",
    "remoteWork": True,
    "salaryQualification": {"title": "Старший (Senior)"},
    "company": {"title": "IBS"},
    "skills": [{"title": "Java"}, {"title": "Spring"}],
    "divisions": [{"title": "Бэкенд разработчик"}],
    "locations": [{"title": "Москва"}],
    "salary": {"formatted": ""},
}

DETAIL_PAGE = """
<html><head>
<meta name="description" content="Fallback text">
<script nonce="x" type="application/ld+json">
{"@context": "https://schema.org", "@type": "JobPosting", "title": "Java",
 "description": "<p>Задачи:<br>микросервисы</p><ul><li>Java 17</li><li>Kafka &amp; Spring</li></ul>",
 "jobLocationType": "TELECOMMUTE", "hiringOrganization": {"name": "Acme"}}
</script></head></html>
"""


def test_hirehi_card_is_parsed():
    [lead] = parse_cards(HIREHI_CARD, "https://hirehi.ru/?search=java", "hirehi")

    assert lead.key == "hirehi:331253"
    assert lead.url == "https://hirehi.ru/development/java-developer-in-high-load-systems-331253"
    assert lead.title == "java developer in high-load systems"
    assert lead.company == "Техинвест"
    assert "удалённо" in lead.text and lead.needs_details


def test_hirehi_page_url_keeps_repeated_params():
    url = "https://hirehi.ru/?level=senior&level=middle&search=java"

    assert page_url(url, 1) == url
    assert page_url(url, 3) == "https://hirehi.ru/?level=senior&level=middle&search=java&page=3"


def test_habr_item_and_api_request():
    lead = parse_item(HABR_ITEM, "https://career.habr.com/vacancies?q=java", "habr")
    api, params = api_request("https://career.habr.com/vacancies?q=java&type=all", 2)

    assert lead is not None and lead.key == "habr:1000170300"
    assert lead.url == "https://career.habr.com/vacancies/1000170300"
    assert "Remote work: yes" in lead.text and "Skills: Java, Spring" in lead.text
    assert api == "https://career.habr.com/api/frontend/vacancies"
    assert params == [("q", "java"), ("type", "all"), ("page", "2")]

    office = parse_item({**HABR_ITEM, "remoteWork": False}, "https://career.habr.com/", "habr")
    assert office is not None and "remote" not in office.text.casefold()


def test_linkedin_posts_are_parsed_and_url_is_restli():
    data = {
        "included": [
            {
                "trackingUrn": "urn:li:activity:7123",
                "navigationUrl": "https://www.linkedin.com/feed/update/urn:li:activity:7123/",
                "title": {"text": "Jane Recruiter"},
                "summary": {"text": "We are hiring a remote Java developer\nSpring, Kafka"},
            },
            {"entityUrn": "urn:li:fsd_profile:1", "title": {"text": "No summary, not a post"}},
        ]
    }
    [lead] = parse_posts(data, "linkedin")
    url = search_url("вакансия java", "past-24h", 10, "voyagerSearchDashClusters.abc")

    assert lead.key == "linkedin:7123" and not lead.needs_details
    assert lead.title == "We are hiring a remote Java developer"
    assert "start:10" in url and "List(CONTENT)" in url and "queryId=voyagerSearchDashClusters.abc" in url
    assert "keywords:%D0%B2%D0%B0%D0%BA" in url


def test_description_from_json_ld_and_meta_fallback():
    text = description_from_page(DETAIL_PAGE)

    assert "микросервисы" in text and "Kafka & Spring" in text
    assert "TELECOMMUTE" in text and "Acme" in text
    assert description_from_page('<meta name="description" content="Only meta">') == "Only meta"
    assert html_to_text("<p>a</p><p>b</p>") == "a\nb"


def test_keyword_groups_are_and_of_ors():
    groups = [["java"], ["remote", "удалён"]]

    assert matches_keywords("Senior JAVA, удалённо", groups)
    assert matches_keywords("Java developer. Remote work: yes", groups)
    assert not matches_keywords("Java developer, офис в Москве", groups)
    assert matches_keywords("anything", [])


def test_parse_match_clamps_and_zeroes_non_vacancies():
    result = parse_match('```json\n{"isVacancy": true, "matchPercent": "140", "gaps": ["Go"]}\n```')
    not_a_job = parse_match('{"isVacancy": false, "matchPercent": 80}')

    assert result.match_percent == 100 and result.gaps == ["Go"]
    assert not not_a_job.is_vacancy and not_a_job.match_percent == 0
    with pytest.raises(MatchParseError):
        parse_match("I think about 70%")
    with pytest.raises(MatchParseError):
        parse_match('{"matchPercent": "high"}')


def test_match_prompt_carries_cv_and_vacancy():
    lead = VacancyLead(source="habr", key="habr:1", url="https://x", title="Java Dev", text="Kafka")
    prompt = build_match_prompt(lead, {"skills": ["Java"]})

    assert "candidateProfile:" in prompt and '"Java"' in prompt
    assert "vacancy:" in prompt and '"Kafka"' in prompt and "matchPercent" in prompt


def test_seen_store_round_trip_prune_and_corrupt_file(tmp_path):
    path = tmp_path / "state.json"
    store = SeenStore.load(path)
    store.add("habr:1", date(2026, 12, 3))
    store.add("habr:old", date(2026, 1, 1))
    store.prune(date(2026, 12, 3))
    store.save()

    reloaded = SeenStore.load(path)
    assert "habr:1" in reloaded and "habr:old" not in reloaded and len(reloaded) == 1

    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigFileError):
        SeenStore.load(path)


def test_sources_config_validation():
    with pytest.raises(ValueError):
        VacancySourcesConfig.model_validate({"sources": [{"name": "h", "type": "habr"}]})
    with pytest.raises(ValueError):
        VacancySourcesConfig.model_validate(
            {"sources": [{"name": "l", "type": "linkedin_posts", "keywords": "java"}]}
        )
    with pytest.raises(ValueError):
        VacancySourcesConfig.model_validate({"sources": [{"name": "h", "type": "ftp", "url": "x"}]})


def test_real_resources_file_is_valid():
    """The developer's own config/vacancy-sources.json, as the job will read it."""
    if not get_settings().VACANCY_SOURCES:
        pytest.skip("VACANCY_SOURCES is not set in config/.env yet")
    config = load_vacancy_sources()
    assert {source.type for source in config.sources} <= set(runner.COLLECTORS)


def test_schedule_times():
    at = parse_time("09:00")

    assert at == time(9, 0)
    assert next_run_at(datetime(2026, 12, 3, 8, 59), at) == datetime(2026, 12, 3, 9, 0)
    assert next_run_at(datetime(2026, 12, 3, 9, 0), at) == datetime(2026, 12, 4, 9, 0)
    with pytest.raises(ValueError):
        parse_time("9am")


def test_report_format():
    lead = VacancyLead(source="habr", key="habr:1", url="https://x", title="Java Dev", company="IBS")
    match = VacancyMatch(lead=lead, result=MatchResult(True, 72, "Strong Spring fit.", ["Java"], ["Go"]))
    when = datetime(2026, 12, 3, 9, 0)

    report = format_report([match], 50, when)
    assert report.startswith("Vacancy search, Dec 3, 2026: 1 new vacancies")
    assert "[72%] Java Dev (IBS)" in report and "Gaps: Go" in report
    assert "no new vacancy" in format_report([], 50, when)


async def _fake_collect(source, client, throttle):
    return [
        VacancyLead(source=source.name, key="t:1", url="https://a", title="Java remote", text="java remote", needs_details=False),
        VacancyLead(source=source.name, key="t:2", url="https://b", title="Java office", text="java office", needs_details=False),
        VacancyLead(source=source.name, key="t:3", url="https://c", title="Java remote weak", text="java remote", needs_details=False),
    ]


def test_run_search_filters_judges_and_remembers(tmp_path, monkeypatch):
    sources = tmp_path / "sources.json"
    sources.write_text(
        json.dumps(
            {
                "requiredKeywords": [["java"], ["remote"]],
                "requestDelaySeconds": 0,
                "sources": [{"name": "t", "type": "habr", "url": "https://career.habr.com/vacancies"}],
            }
        ),
        encoding="utf-8",
    )
    settings = get_settings().model_copy(
        update={
            "VACANCY_SOURCES": str(sources),
            "VACANCY_SEARCH_STATE": str(tmp_path / "state.json"),
            "VACANCY_MATCHES": str(tmp_path / "matches.jsonl"),
        }
    )
    monkeypatch.setattr("app.config.config_files.get_settings", lambda: settings)
    monkeypatch.setattr(runner, "get_settings", lambda: settings)
    monkeypatch.setattr(runner, "load_candidate_profile", lambda: {"skills": ["Java"]})
    monkeypatch.setitem(runner.COLLECTORS, "habr", _fake_collect)

    judged: list[str] = []

    async def fake_evaluate(lead, profile):
        judged.append(lead.key)
        return MatchResult(True, 80 if lead.key == "t:1" else 50, "ok")

    monkeypatch.setattr(runner, "evaluate", fake_evaluate)

    import asyncio

    matches = asyncio.run(runner.run_search())
    assert [match.lead.key for match in matches] == ["t:1"]  # 50 is not above 50
    assert judged == ["t:1", "t:3"]  # t:2 dropped by the keyword filter

    lines = (tmp_path / "matches.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0])["matchPercent"] == 80

    judged.clear()
    assert asyncio.run(runner.run_search()) == []
    assert judged == []  # everything was remembered
