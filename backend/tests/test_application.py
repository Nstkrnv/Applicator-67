"""Tests for POST /log-application.

The endpoint tests stub the Sheets client out entirely. The last section drives
that client for real, against a transport that answers in Google's place, so
nothing here touches the network or a spreadsheet.
"""

import json
from datetime import datetime, timedelta, timezone

import anyio
import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from google.auth import jwt

from app.clients import google_sheets_client
from app.clients.google_sheets_client import GoogleSheetsError, _range_for
from app.config.config_files import GoogleSheetsTarget, load_log_fields
from app.main import create_app
from app.schemas.application import LOGGABLE_FIELDS, ApplicationLogRequest
from app.services import application_service
from app.services.application_service import build_row, log_columns
from app.utils.normalization import (
    normalize_cell,
    normalize_company,
    normalize_role,
    normalize_text,
)

FIELDS = ["appliedAt", "company", "role", "location", "url"]

APPLICATION = {
    "company": "Example Company",
    "role": "Backend Engineer",
    "location": "Remote",
    "description": "Build and run payment integrations.",
    "url": "https://example.com/jobs/1",
    "coverLetter": "Dear hiring team, ...",
    "appliedAt": "2026-09-11T09:30:00+00:00",
}

LOGGED_ROW = ["2026-09-11T09:30:00+00:00", "Example Company", "Backend Engineer", "Remote", APPLICATION["url"]]


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def sheet(monkeypatch):
    """A fake worksheet: `rows` is what is read, `appended` what was written."""

    class Sheet:
        def __init__(self) -> None:
            self.rows: list[list[str]] = []
            self.appended: list[list[str]] = []
            self.fields: list[str] = list(FIELDS)
            self.reads = 0

        def contains(self, *rows: list[str]) -> None:
            self.rows = [list(row) for row in rows]

    fake = Sheet()

    async def fake_get_rows() -> list[list[str]]:
        fake.reads += 1
        return [list(row) for row in fake.rows]

    async def fake_append_row(values) -> int:
        fake.appended.append(list(values))
        return len(fake.rows) + len(fake.appended)

    monkeypatch.setattr(application_service, "get_rows", fake_get_rows)
    monkeypatch.setattr(application_service, "append_row", fake_append_row)
    monkeypatch.setattr(application_service, "load_log_fields", lambda: list(fake.fields))
    return fake


# --- The happy path -------------------------------------------------------


def test_logs_an_application_into_an_empty_sheet(client, sheet):
    response = client.post("/log-application", json=APPLICATION)

    assert response.status_code == 200
    assert response.json() == {"logged": True, "duplicate": False, "row": 2, "columns": FIELDS}

    # An empty ledger gets its header first, then the application.
    assert sheet.appended == [FIELDS, LOGGED_ROW]


def test_header_is_not_written_again(client, sheet):
    sheet.contains(FIELDS)

    client.post("/log-application", json=APPLICATION)

    assert sheet.appended == [LOGGED_ROW]


def test_configured_order_decides_the_row(client, sheet):
    sheet.fields = ["url", "role", "company"]
    sheet.contains(sheet.fields)

    client.post("/log-application", json=APPLICATION)

    assert sheet.appended == [[APPLICATION["url"], "Backend Engineer", "Example Company"]]


def test_camel_case_columns_are_filled(client, sheet):
    sheet.fields = ["coverLetter", "appliedAt", "company", "role"]
    sheet.contains(sheet.fields)

    client.post("/log-application", json=APPLICATION)

    assert sheet.appended[0][:2] == ["Dear hiring team, ...", "2026-09-11T09:30:00+00:00"]


def test_unresolved_fields_become_empty_cells(client, sheet):
    sheet.contains(FIELDS)

    client.post(
        "/log-application",
        json={"company": "Example Company", "role": "Backend Engineer", "url": "https://x/1"},
    )

    # location was never parsed: an empty cell, never the word "None".
    assert sheet.appended[0][3] == ""


# --- The timestamp --------------------------------------------------------


def test_the_client_timestamp_is_kept(client, sheet):
    sheet.contains(FIELDS)

    client.post("/log-application", json=APPLICATION)

    assert sheet.appended[0][0] == "2026-09-11T09:30:00+00:00"


def test_a_missing_timestamp_becomes_now(client, sheet):
    sheet.contains(FIELDS)
    payload = {key: value for key, value in APPLICATION.items() if key != "appliedAt"}

    client.post("/log-application", json=payload)

    logged = datetime.fromisoformat(sheet.appended[0][0])
    assert abs(logged - datetime.now(timezone.utc)) < timedelta(minutes=1)


# --- Duplicates -----------------------------------------------------------


def test_an_already_logged_job_is_refused(client, sheet):
    sheet.contains(FIELDS, LOGGED_ROW)

    response = client.post("/log-application", json=APPLICATION)

    assert response.status_code == 200
    assert response.json() == {"logged": False, "duplicate": True, "row": 2, "columns": FIELDS}
    assert sheet.appended == []


def test_a_human_header_does_not_hide_a_duplicate(client, sheet):
    # A real ledger is headed in words -- "Applied at", not "appliedAt". The
    # heading is compared like any other row and matches nothing, so the
    # application below it is still found, at the row a person would read.
    sheet.contains(["Applied at", "Company", "Role", "Location", "Link"], LOGGED_ROW)

    response = client.post("/log-application", json=APPLICATION)

    assert response.json() == {"logged": False, "duplicate": True, "row": 2, "columns": FIELDS}
    assert sheet.appended == []


def test_the_row_number_counts_from_one(client, sheet):
    # No row is skipped, so an application sitting in row 1 is reported as row 1.
    sheet.contains(LOGGED_ROW)

    assert client.post("/log-application", json=APPLICATION).json()["row"] == 1


def test_case_and_spacing_do_not_hide_a_duplicate(client, sheet):
    sheet.contains(FIELDS, ["", "  EXAMPLE   company ", "backend engineer", "", ""])

    assert client.post("/log-application", json=APPLICATION).json()["duplicate"] is True


def test_the_same_job_under_another_url_is_still_a_duplicate(client, sheet):
    sheet.contains(FIELDS, [*LOGGED_ROW[:4], "https://another-board.example/posting/99"])

    assert client.post("/log-application", json=APPLICATION).json()["duplicate"] is True


def test_the_same_role_elsewhere_is_not_a_duplicate(client, sheet):
    sheet.contains(FIELDS, ["", "Another Company", "Backend Engineer", "", ""])

    assert client.post("/log-application", json=APPLICATION).json()["duplicate"] is False
    assert sheet.appended == [LOGGED_ROW]


def test_another_role_at_the_same_company_is_not_a_duplicate(client, sheet):
    sheet.contains(FIELDS, ["", "Example Company", "Frontend Engineer", "", ""])

    assert client.post("/log-application", json=APPLICATION).json()["duplicate"] is False


def test_a_row_missing_the_key_columns_never_matches(client, sheet):
    # Sheets trims trailing empty cells, so a half-filled row comes back short.
    sheet.contains(FIELDS, ["2026-01-01T00:00:00+00:00"], ["", "Example Company"])

    assert client.post("/log-application", json=APPLICATION).json()["duplicate"] is False


# --- Bad requests and bad configuration -----------------------------------


def test_an_application_without_a_company_is_refused(client, sheet):
    sheet.contains(FIELDS)
    payload = {key: value for key, value in APPLICATION.items() if key != "company"}

    response = client.post("/log-application", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"].startswith("Company must be filled in")
    assert sheet.appended == []


def test_an_application_without_a_role_is_refused(client, sheet):
    sheet.contains(FIELDS)

    response = client.post("/log-application", json={**APPLICATION, "role": None})

    assert response.status_code == 422
    assert response.json()["detail"].startswith("Role must be filled in")
    assert sheet.appended == []


def test_a_company_of_only_whitespace_counts_as_missing(client, sheet):
    sheet.contains(FIELDS)

    response = client.post("/log-application", json={**APPLICATION, "company": "   "})

    assert response.status_code == 422
    assert sheet.appended == []


def test_the_sheet_is_not_read_for_an_application_that_cannot_be_logged(client, sheet):
    # Validation comes before the Sheets round trip, not after it.
    client.post("/log-application", json={**APPLICATION, "role": None})

    assert sheet.reads == 0


def test_url_is_required(client, sheet):
    payload = {key: value for key, value in APPLICATION.items() if key != "url"}

    assert client.post("/log-application", json=payload).status_code == 422


def test_a_column_no_application_carries_is_a_config_error(client, sheet):
    sheet.fields = ["company", "role", "salary"]

    response = client.post("/log-application", json=APPLICATION)

    assert response.status_code == 500
    assert "LOG_FIELDS" in response.json()["detail"]
    assert "salary" in response.json()["detail"]


def test_duplicate_detection_needs_company_and_role(client, sheet):
    sheet.fields = ["appliedAt", "company", "url"]

    response = client.post("/log-application", json=APPLICATION)

    assert response.status_code == 500
    assert "role" in response.json()["detail"]
    assert sheet.appended == []


def test_a_sheets_failure_is_a_bad_gateway(client, sheet, monkeypatch):
    async def failing_get_rows() -> list[list[str]]:
        raise GoogleSheetsError("Google Sheets answered 403: The caller does not have permission")

    monkeypatch.setattr(application_service, "get_rows", failing_get_rows)

    response = client.post("/log-application", json=APPLICATION)

    assert response.status_code == 502
    assert "does not have permission" in response.json()["detail"]


# --- The pieces on their own ----------------------------------------------


def test_normalize_text_is_a_comparison_key():
    assert normalize_text("  ACME   Ltd.\n") == "acme ltd."
    # A non-breaking space pasted from a job board folds to a plain one.
    assert normalize_text("Acme\u00a0Ltd.") == normalize_text("Acme Ltd.") == "acme ltd."
    assert normalize_text(None) == normalize_text("   ") == ""


def test_normalize_company_trims_lowercases_and_collapses():
    assert normalize_company("  Example   Company  ") == "example company"
    assert normalize_company("EXAMPLE COMPANY") == "example company"
    assert normalize_company("Example\tCompany\n") == "example company"
    assert normalize_company(None) == ""


def test_normalize_role_trims_lowercases_and_collapses():
    assert normalize_role("  Senior   Backend  Engineer  ") == "senior backend engineer"
    assert normalize_role("SENIOR BACKEND ENGINEER") == "senior backend engineer"
    assert normalize_role("Senior\nBackend\tEngineer") == "senior backend engineer"
    assert normalize_role(None) == ""


def test_normalize_cell_keeps_the_text_it_is_given():
    assert normalize_cell("  Berlin, Germany  ") == "Berlin, Germany"
    # Line breaks inside a description survive; only the edges are trimmed.
    assert normalize_cell("First line.\n\nSecond line.\n") == "First line.\n\nSecond line."
    assert normalize_cell(None) == ""


def test_a_worksheet_name_is_quoted_for_the_url():
    assert _range_for("Applications") == "%27Applications%27"
    # A single quote in the name is doubled, per A1 notation.
    assert _range_for("Bob's jobs") == "%27Bob%27%27s%20jobs%27"


def test_build_row_is_driven_by_the_configured_fields():
    application = ApplicationLogRequest(url="https://example.com/1", company="Acme")

    assert build_row(application, ["company", "url", "location"]) == [
        "Acme",
        "https://example.com/1",
        "",
    ]


def test_the_real_log_fields_name_real_columns():
    fields = load_log_fields()

    assert fields and all(field in LOGGABLE_FIELDS for field in fields)
    assert log_columns() == fields


# --- The Google Sheets client ---------------------------------------------

TOKEN_URI = "https://oauth2.googleapis.com/token"

CREDENTIALS = {
    "client_email": "applicator@example.iam.gserviceaccount.com",
    "private_key": "-----BEGIN PRIVATE KEY-----\nnot used: the signer is stubbed\n-----END PRIVATE KEY-----\n",
    "token_uri": TOKEN_URI,
}


@pytest.fixture
def google(monkeypatch):
    """Google, answering over a fake transport. `calls` records what it saw."""

    class Google:
        def __init__(self) -> None:
            self.calls: list[httpx.Request] = []
            self.values: list[list[str]] = []
            self.updated_range: str | None = "'Applications'!A7:E7"
            self.failure: tuple[str, int, dict] | None = None

        def fails_with(self, host: str, status_code: int, body: dict) -> None:
            self.failure = (host, status_code, body)

    fake = Google()

    def handler(request: httpx.Request) -> httpx.Response:
        fake.calls.append(request)

        if fake.failure and fake.failure[0] in request.url.host:
            _, status_code, body = fake.failure
            return httpx.Response(status_code, json=body)

        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "token-abc", "expires_in": 3600})

        if request.method == "GET":
            return httpx.Response(200, json={"values": fake.values})

        return httpx.Response(200, json={"updates": {"updatedRange": fake.updated_range}})

    monkeypatch.setattr(
        google_sheets_client,
        "_http_client",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr(
        google_sheets_client,
        "load_google_sheets_target",
        lambda: GoogleSheetsTarget("SHEET_ID", "Applications"),
    )
    monkeypatch.setattr(google_sheets_client, "load_google_credentials", lambda: CREDENTIALS)
    monkeypatch.setattr(google_sheets_client, "_signed_assertion", lambda credentials: "assertion")
    google_sheets_client.forget_access_token()
    return fake


def test_get_rows_asks_for_the_whole_worksheet(google):
    google.values = [["appliedAt", "company"], ["2026-09-11T09:30:00+00:00", "Example Company"]]

    rows = anyio.run(google_sheets_client.get_rows)

    assert rows == google.values
    request = google.calls[-1]
    assert request.method == "GET"
    assert "/v4/spreadsheets/SHEET_ID/values/%27Applications%27" in str(request.url)
    assert "majorDimension=ROWS" in str(request.url)
    assert request.headers["Authorization"] == "Bearer token-abc"


def test_get_rows_of_an_empty_worksheet(google):
    # Sheets omits `values` entirely rather than sending an empty list.
    assert anyio.run(google_sheets_client.get_rows) == []


def test_append_row_says_where_the_row_landed(google):
    row = anyio.run(google_sheets_client.append_row, ["a", "b"])

    assert row == 7
    request = google.calls[-1]
    assert request.method == "POST"
    assert "/values/%27Applications%27:append" in str(request.url)
    assert "valueInputOption=RAW" in str(request.url)
    assert "insertDataOption=INSERT_ROWS" in str(request.url)
    assert json.loads(request.content) == {"values": [["a", "b"]]}


def test_append_row_survives_an_answer_without_a_range(google):
    google.updated_range = None

    assert anyio.run(google_sheets_client.append_row, ["a"]) is None


def test_the_access_token_is_minted_once_and_reused(google):
    anyio.run(google_sheets_client.get_rows)
    anyio.run(google_sheets_client.get_rows)

    token_calls = [call for call in google.calls if call.url.host == "oauth2.googleapis.com"]
    assert len(token_calls) == 1


def test_googles_own_words_survive_a_refusal(google):
    google.fails_with(
        "sheets.googleapis.com",
        403,
        {"error": {"message": "The caller does not have permission", "status": "PERMISSION_DENIED"}},
    )

    with pytest.raises(GoogleSheetsError, match="does not have permission"):
        anyio.run(google_sheets_client.get_rows)


def test_a_rejected_key_is_reported_as_such(google):
    google.fails_with(
        "oauth2.googleapis.com",
        400,
        {"error": "invalid_grant", "error_description": "Invalid JWT Signature."},
    )

    with pytest.raises(GoogleSheetsError, match="invalid_grant: Invalid JWT Signature."):
        anyio.run(google_sheets_client.get_rows)


def test_the_assertion_is_a_jwt_for_the_sheets_scope():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    credentials = {
        **CREDENTIALS,
        "private_key": key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ).decode("ascii"),
    }

    claims = jwt.decode(google_sheets_client._signed_assertion(credentials), verify=False)

    assert claims["iss"] == CREDENTIALS["client_email"]
    assert claims["aud"] == TOKEN_URI
    assert claims["scope"] == google_sheets_client.SHEETS_SCOPE
    assert claims["exp"] > claims["iat"]
