"""Smoke tests for the cover-letter routes. The LLM call is stubbed throughout."""

import json
from pathlib import Path
from typing import Callable

import pytest
from fastapi.testclient import TestClient

from app.clients.llm_client import LlmError
from app.config.config_files import (
    ConfigFileError,
    UnknownLocaleError,
    available_cover_letter_locales,
    load_candidate_profile,
    load_cover_letter_rules,
)
from app.config.settings import get_settings
from app.main import create_app
from app.prompts.cover_letter_prompt import build_cover_letter_prompt
from app.schemas.vacancy import Vacancy

VACANCY = {
    "company": "Example Company",
    "role": "Backend Engineer",
    "location": "Remote",
    "description": "Build and run payment integrations.",
    "url": "https://example.com/jobs/1",
}

#: The locale of the prompt file in the developer's own ``config/``. Used only
#: by the tests that read it on purpose; every other test writes its own.
REAL_LOCALE = "en"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def prompts(tmp_path, monkeypatch) -> Callable[..., Path]:
    """Point ``COVER_LETTER_PROMPT`` at prompt files the test wrote itself.

    Discovery is the thing under test, so it has to run against a directory
    whose contents are known -- not against whatever the developer happens to
    have in ``config/``. The pattern is made absolute so only this one key
    moves: the candidate profile still loads from the real ``config/``.
    """

    def write(files: dict[str, str], *, pattern: str = "cover-letter-prompt.*") -> Path:
        for name, text in files.items():
            (tmp_path / name).write_text(text, encoding="utf-8")

        settings = get_settings().model_copy(
            update={"COVER_LETTER_PROMPT": str(tmp_path / pattern)}
        )
        monkeypatch.setattr("app.config.config_files.get_settings", lambda: settings)
        return tmp_path

    return write


@pytest.fixture
def sent_prompts(monkeypatch) -> list[str]:
    """Every prompt the service handed the model, in order."""
    prompts_sent: list[str] = []

    async def fake_generate_text(prompt: str) -> str:
        prompts_sent.append(prompt)
        return "Generated letter."

    monkeypatch.setattr("app.services.cover_letter_service.generate_text", fake_generate_text)
    return prompts_sent


def test_returns_generated_cover_letter(client, monkeypatch):
    prompts: list[str] = []

    async def fake_generate_text(prompt: str) -> str:
        prompts.append(prompt)
        return "  Generated letter.  "

    monkeypatch.setattr(
        "app.services.cover_letter_service.generate_text", fake_generate_text
    )

    response = client.post("/cover-letter", params={"locale": REAL_LOCALE}, json=VACANCY)

    assert response.status_code == 200
    assert response.json() == {"coverLetter": "  Generated letter.  "}

    # The prompt carries the rules, the profile and the vacancy.
    prompt = prompts[0]
    assert "candidateProfile:" in prompt
    assert "vacancy:" in prompt
    assert "Example Company" in prompt
    assert load_cover_letter_rules(REAL_LOCALE) in prompt


def test_url_is_required(client):
    payload = {key: value for key, value in VACANCY.items() if key != "url"}
    response = client.post("/cover-letter", params={"locale": REAL_LOCALE}, json=payload)
    assert response.status_code == 422


def test_locale_is_required(client):
    # No default. A letter is written in the language of the prompt behind the
    # locale, so guessing one would mean guessing the language.
    assert client.post("/cover-letter", json=VACANCY).status_code == 422


def test_llm_failure_is_a_bad_gateway(client, monkeypatch):
    async def failing_generate_text(prompt: str) -> str:
        raise LlmError("boom")

    monkeypatch.setattr(
        "app.services.cover_letter_service.generate_text", failing_generate_text
    )

    response = client.post("/cover-letter", params={"locale": REAL_LOCALE}, json=VACANCY)
    assert response.status_code == 502
    assert response.json()["detail"] == "boom"


def test_prompt_omits_unresolved_fields():
    vacancy = Vacancy(url="https://example.com/jobs/1", company="Example Company")

    prompt = build_cover_letter_prompt(vacancy, {"personal": {}}, "RULES")
    vacancy_json = json.loads(prompt.split("vacancy:\n", 1)[1])

    assert vacancy_json == {"company": "Example Company", "url": VACANCY["url"]}


def test_config_files_load_from_config_dir():
    assert "personal" in load_candidate_profile()
    assert REAL_LOCALE in available_cover_letter_locales()
    assert load_cover_letter_rules(REAL_LOCALE).startswith("You are generating")


# --- Locale discovery ----------------------------------------------------


def test_locales_are_whatever_files_are_there(prompts):
    prompts(
        {
            "cover-letter-prompt.en": "EN rules",
            "cover-letter-prompt.ru": "RU rules",
            # Nothing had to be told that German exists; the file is the whole
            # of adding it.
            "cover-letter-prompt.de": "DE rules",
        }
    )

    assert available_cover_letter_locales() == ["de", "en", "ru"]


def test_discovery_skips_what_is_not_a_language(prompts):
    directory = prompts(
        {
            "cover-letter-prompt.en": "EN rules",
            # A backup and a swap file both match the glob; neither is a locale.
            "cover-letter-prompt.en.bak": "yesterday's EN rules",
            "cover-letter-prompt.ru.swp": "\0",
            # Named nothing like the pattern.
            "candidate-profile_old.json": "{}",
        }
    )
    (directory / "cover-letter-prompt.archive").mkdir()

    assert available_cover_letter_locales() == ["en"]


def test_a_hyphenated_language_tag_is_a_locale(prompts):
    prompts({"cover-letter-prompt.en": "EN rules", "cover-letter-prompt.pt-BR": "PT-BR rules"})

    assert available_cover_letter_locales() == ["en", "pt-BR"]


def test_no_prompt_files_at_all_names_the_pattern(prompts):
    prompts({"candidate-profile_old.json": "{}"})

    with pytest.raises(ConfigFileError) as raised:
        available_cover_letter_locales()

    assert "cover-letter-prompt.*" in str(raised.value)


def test_a_pattern_with_no_wildcard_is_refused(prompts):
    # The old single-file spelling: it can only ever mean one language, so it
    # is called out rather than quietly treated as one.
    prompts({"cover-letter-prompt.txt": "RULES"}, pattern="cover-letter-prompt.txt")

    with pytest.raises(ConfigFileError) as raised:
        available_cover_letter_locales()

    assert "cover-letter-prompt.*" in str(raised.value)


# --- Prompt loading ------------------------------------------------------


def test_each_locale_loads_its_own_prompt(prompts):
    prompts({"cover-letter-prompt.en": "  Write in English.  ", "cover-letter-prompt.ru": "Пиши по-русски."})

    assert load_cover_letter_rules("en") == "Write in English."
    assert load_cover_letter_rules("ru") == "Пиши по-русски."


def test_locale_is_matched_case_insensitively(prompts):
    # The button says RU and the file is called .ru.
    prompts({"cover-letter-prompt.ru": "Пиши по-русски."})

    assert load_cover_letter_rules("RU") == "Пиши по-русски."
    assert load_cover_letter_rules("  ru  ") == "Пиши по-русски."


def test_an_empty_prompt_file_is_a_config_error(prompts):
    prompts({"cover-letter-prompt.en": "   \n  "})

    with pytest.raises(ConfigFileError) as raised:
        load_cover_letter_rules("en")

    # The locale exists; the file behind it is the problem.
    assert not isinstance(raised.value, UnknownLocaleError)
    assert "empty" in str(raised.value)


# --- Invalid locales -----------------------------------------------------


def test_unknown_locale_lists_what_there_is(prompts):
    prompts({"cover-letter-prompt.en": "EN rules", "cover-letter-prompt.ru": "RU rules"})

    with pytest.raises(UnknownLocaleError) as raised:
        load_cover_letter_rules("de")

    message = str(raised.value)
    assert "'de'" in message
    assert "en, ru" in message
    # And how to make it exist.
    assert "cover-letter-prompt.de" in message


def test_locale_cannot_choose_the_file(prompts):
    directory = prompts({"cover-letter-prompt.en": "EN rules"})
    (directory / "secrets.env").write_text("LLM_API_KEY=hunter2", encoding="utf-8")

    # The path is built from a locale that was found on disk, never from the
    # string the request sent, so nothing a caller types can reach a file.
    for attempt in ("../secrets.env", "en/../secrets.env", "secrets.env", "", "  "):
        with pytest.raises(UnknownLocaleError):
            load_cover_letter_rules(attempt)


# --- The routes ----------------------------------------------------------


def test_locales_endpoint_reports_what_config_holds(client, prompts):
    prompts({"cover-letter-prompt.en": "EN rules", "cover-letter-prompt.ru": "RU rules"})

    response = client.get("/cover-letter/locales")

    assert response.status_code == 200
    assert response.json() == {"locales": ["en", "ru"]}


def test_locales_endpoint_reports_a_broken_pattern(client, prompts):
    prompts({"cover-letter-prompt.en": "EN rules"}, pattern="cover-letter-prompt.txt")

    response = client.get("/cover-letter/locales")

    assert response.status_code == 500
    assert "cover-letter-prompt.*" in response.json()["detail"]


def test_the_selected_locale_picks_the_prompt(client, prompts, sent_prompts):
    prompts({"cover-letter-prompt.en": "Write in English.", "cover-letter-prompt.ru": "Пиши по-русски."})

    for locale in ("en", "ru"):
        assert client.post("/cover-letter", params={"locale": locale}, json=VACANCY).status_code == 200

    assert sent_prompts[0].startswith("Write in English.")
    assert sent_prompts[1].startswith("Пиши по-русски.")
    # The locale chose the rules and nothing else: both prompts carry the same
    # vacancy, and neither carries the locale itself as a vacancy field.
    for prompt in sent_prompts:
        assert "Example Company" in prompt
        assert '"locale"' not in prompt


def test_unknown_locale_is_a_bad_request(client, prompts, sent_prompts):
    prompts({"cover-letter-prompt.en": "EN rules"})

    response = client.post("/cover-letter", params={"locale": "de"}, json=VACANCY)

    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "'de'" in detail
    assert "en" in detail
    # Refused before anything was spent on the model.
    assert sent_prompts == []
