"""Tests for POST /parser. The LLM call is stubbed throughout."""

import json

import pytest
from fastapi.testclient import TestClient

from app.clients.llm_client import LlmError
from app.main import create_app
from app.prompts.parser_prompt import MAX_PAGE_TEXT_CHARS, build_parser_prompt
from app.schemas.vacancy import Vacancy
from app.services import llm_parser_service

URL = "https://example.com/job/123"

REQUEST = {
    "url": URL,
    "pageText": "Example Company is hiring a Backend Engineer in Berlin, Germany.",
    "parsedVacancy": {
        "company": None,
        "role": "Backend Engineer",
        "location": None,
        "description": "Build payment integrations.",
        "url": URL,
    },
    "missingFields": ["company", "location"],
}


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def stub_llm(monkeypatch, reply, capture: list[str] | None = None):
    async def fake_generate_text(prompt: str, **kwargs) -> str:
        if capture is not None:
            capture.append(prompt)
        return reply

    monkeypatch.setattr(llm_parser_service, "generate_text", fake_generate_text)


def test_returns_only_the_requested_fields(client, monkeypatch):
    # The model answers with a field nobody asked about, and it must not leak.
    stub_llm(
        monkeypatch,
        json.dumps(
            {"company": "Example Company", "location": "Berlin, Germany", "role": "CEO"}
        ),
    )

    response = client.post("/parser", json=REQUEST)

    assert response.status_code == 200
    assert response.json() == {"company": "Example Company", "location": "Berlin, Germany"}


def test_unresolved_field_comes_back_null(client, monkeypatch):
    stub_llm(monkeypatch, json.dumps({"company": "Example Company", "location": None}))

    body = client.post("/parser", json=REQUEST).json()

    # Asked about but unknown: present and null, not absent and not invented.
    assert body == {"company": "Example Company", "location": None}


def test_blank_and_wrong_typed_values_become_null(client, monkeypatch):
    stub_llm(monkeypatch, json.dumps({"company": "   ", "location": {"city": "Berlin"}}))

    assert client.post("/parser", json=REQUEST).json() == {"company": None, "location": None}


def test_skills_array_is_joined(client, monkeypatch):
    stub_llm(monkeypatch, json.dumps({"skills": ["Java", "  ", "Spring Boot"]}))

    response = client.post("/parser", json={**REQUEST, "missingFields": ["skills"]})

    assert response.json() == {"skills": "Java\nSpring Boot"}


def test_url_can_never_be_requested(client):
    response = client.post("/parser", json={**REQUEST, "missingFields": ["url"]})

    assert response.status_code == 422
    assert "url cannot be requested" in response.text


def test_unknown_field_is_rejected(client):
    response = client.post("/parser", json={**REQUEST, "missingFields": ["salary"]})

    assert response.status_code == 422


def test_empty_missing_fields_is_rejected(client):
    assert client.post("/parser", json={**REQUEST, "missingFields": []}).status_code == 422


def test_page_text_is_required(client):
    payload = {**REQUEST, "pageText": ""}

    assert client.post("/parser", json=payload).status_code == 422


def test_non_json_reply_is_a_bad_gateway(client, monkeypatch):
    stub_llm(monkeypatch, "Sorry, I could not find the company.")

    response = client.post("/parser", json=REQUEST)

    assert response.status_code == 502
    assert "did not return JSON" in response.json()["detail"]


def test_fenced_json_is_tolerated(client, monkeypatch):
    stub_llm(monkeypatch, '```json\n{"company": "Example Company", "location": null}\n```')

    assert client.post("/parser", json=REQUEST).json() == {
        "company": "Example Company",
        "location": None,
    }


def test_llm_failure_is_a_bad_gateway(client, monkeypatch):
    async def failing(prompt: str, **kwargs) -> str:
        raise LlmError("upstream is down")

    monkeypatch.setattr(llm_parser_service, "generate_text", failing)

    response = client.post("/parser", json=REQUEST)
    assert response.status_code == 502
    assert response.json()["detail"] == "upstream is down"


def test_prompt_carries_rules_page_and_question():
    vacancy = Vacancy(url=URL, role="Backend Engineer", company=None)

    prompt = build_parser_prompt(
        parser_prompt="RULES",
        url=URL,
        page_text="PAGE BODY",
        parsed_vacancy=vacancy,
        missing_fields=["company", "location"],
    )

    assert prompt.startswith("RULES")
    assert "missingFields:" in prompt
    assert "pageContent:" in prompt
    assert "PAGE BODY" in prompt
    assert URL in prompt
    # Already-resolved values are shown; unresolved ones are not shown as null.
    assert "Backend Engineer" in prompt
    assert '"company"' in prompt.split("OUTPUT CONTRACT")[1]
    assert "Never invent" in prompt


def test_prompt_truncates_a_huge_page():
    prompt = build_parser_prompt(
        parser_prompt="RULES",
        url=URL,
        page_text="x" * (MAX_PAGE_TEXT_CHARS + 5_000),
        parsed_vacancy=Vacancy(url=URL),
        missing_fields=["company"],
    )

    assert "[page text truncated]" in prompt
    # Isolate the page text itself: "x" also occurs in the surrounding prose.
    page_text = prompt.split("pageContent:\n\n", 1)[1]
    page_text = page_text.split("[page text truncated]", 1)[0].rstrip("\n")
    assert page_text == "x" * MAX_PAGE_TEXT_CHARS


def test_configured_fields_bound_what_the_model_may_resolve(client, monkeypatch):
    # url is required of a parse but is never the model's job.
    monkeypatch.setattr(
        llm_parser_service,
        "load_required_parser_fields",
        lambda: ["company", "role", "location", "description", "skills", "url"],
    )

    assert llm_parser_service.fields_the_model_may_resolve() == [
        "company",
        "role",
        "location",
        "description",
        "skills",
    ]


def test_field_outside_the_configured_list_is_refused(client, monkeypatch):
    monkeypatch.setattr(
        llm_parser_service, "load_required_parser_fields", lambda: ["company", "url"]
    )

    response = client.post("/parser", json={**REQUEST, "missingFields": ["location"]})

    assert response.status_code == 422
    assert "REQUIRED_PARSER_FIELDS" in response.json()["detail"]
