"""Smoke tests for POST /cover-letter. The LLM call is stubbed throughout."""

import json

import pytest
from fastapi.testclient import TestClient

from app.clients.llm_client import LlmError
from app.config.config_files import load_candidate_profile, load_cover_letter_rules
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


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def test_returns_generated_cover_letter(client, monkeypatch):
    prompts: list[str] = []

    async def fake_generate_text(prompt: str) -> str:
        prompts.append(prompt)
        return "  Generated letter.  "

    monkeypatch.setattr(
        "app.services.cover_letter_service.generate_text", fake_generate_text
    )

    response = client.post("/cover-letter", json=VACANCY)

    assert response.status_code == 200
    assert response.json() == {"coverLetter": "  Generated letter.  "}

    # The prompt carries the rules, the profile and the vacancy.
    prompt = prompts[0]
    assert "candidateProfile:" in prompt
    assert "vacancy:" in prompt
    assert "Example Company" in prompt
    assert load_cover_letter_rules() in prompt


def test_url_is_required(client):
    payload = {key: value for key, value in VACANCY.items() if key != "url"}
    assert client.post("/cover-letter", json=payload).status_code == 422


def test_llm_failure_is_a_bad_gateway(client, monkeypatch):
    async def failing_generate_text(prompt: str) -> str:
        raise LlmError("boom")

    monkeypatch.setattr(
        "app.services.cover_letter_service.generate_text", failing_generate_text
    )

    response = client.post("/cover-letter", json=VACANCY)
    assert response.status_code == 502
    assert response.json()["detail"] == "boom"


def test_prompt_omits_unresolved_fields():
    vacancy = Vacancy(url="https://example.com/jobs/1", company="Example Company")

    prompt = build_cover_letter_prompt(vacancy, {"personal": {}}, "RULES")
    vacancy_json = json.loads(prompt.split("vacancy:\n", 1)[1])

    assert vacancy_json == {"company": "Example Company", "url": VACANCY["url"]}


def test_config_files_load_from_config_dir():
    assert "personal" in load_candidate_profile()
    assert load_cover_letter_rules().startswith("You are generating")
