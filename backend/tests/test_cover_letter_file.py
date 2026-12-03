"""``POST /cover-letter/pdf``: naming, collisions and the target folder.

Every test points ``COVER_LETTERS_DIR`` at its own temporary folder, so the real
letters folder is never touched.
"""

import base64

import pytest
from fastapi.testclient import TestClient

from app.config.settings import get_settings
from app.main import create_app
from app.services.cover_letter_file_service import role_for_file_name

PDF = b"%PDF-1.3\n% a tiny stand-in for a real cover letter\n%%EOF\n"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def letters(tmp_path, monkeypatch):
    directory = tmp_path / "letters"
    settings = get_settings().model_copy(update={"COVER_LETTERS_DIR": str(directory)})
    monkeypatch.setattr("app.config.config_files.get_settings", lambda: settings)
    return directory


def save(client: TestClient, role, pdf: bytes = PDF):
    return client.post(
        "/cover-letter/pdf",
        json={"role": role, "pdfBase64": base64.b64encode(pdf).decode("ascii")},
    )


def test_saves_as_korneva_role_in_configured_folder(client, letters):
    response = save(client, "Backend Engineer")

    assert response.status_code == 200
    body = response.json()
    assert body["fileName"] == "Korneva_Backend_Engineer.pdf"
    assert (letters / "Korneva_Backend_Engineer.pdf").read_bytes() == PDF
    assert body["path"] == str(letters / "Korneva_Backend_Engineer.pdf")


def test_collisions_get_increasing_suffixes_and_nothing_is_overwritten(client, letters):
    first = PDF + b"first"
    names = [save(client, "QA", first).json()["fileName"]]
    names += [save(client, "QA").json()["fileName"] for _ in range(2)]

    assert names == ["Korneva_QA.pdf", "Korneva_QA_1.pdf", "Korneva_QA_2.pdf"]
    assert (letters / "Korneva_QA.pdf").read_bytes() == first


def test_fills_the_first_free_suffix(client, letters):
    letters.mkdir()
    (letters / "Korneva_QA.pdf").write_bytes(PDF)
    (letters / "Korneva_QA_2.pdf").write_bytes(PDF)

    assert save(client, "QA").json()["fileName"] == "Korneva_QA_1.pdf"


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("Senior Backend Engineer (m/w/d)", "Senior_Backend_Engineer_(m_w_d)"),
        ("Lead: QA / Test.", "Lead_QA_Test"),
        ("Разработчик Python", "Разработчик_Python"),
        (None, "Cover_Letter"),
        ("  ", "Cover_Letter"),
    ],
)
def test_role_is_made_safe_for_a_file_name(role, expected):
    assert role_for_file_name(role) == expected


def test_rejects_something_that_is_not_a_pdf(client, letters):
    response = save(client, "QA", b"<html>not a pdf</html>")

    assert response.status_code == 422
    assert not letters.exists() or not any(letters.iterdir())


def test_rejects_invalid_base64(client, letters):
    response = client.post("/cover-letter/pdf", json={"role": "QA", "pdfBase64": "not base64!!"})

    assert response.status_code == 422


def test_unset_folder_is_a_config_error(client, monkeypatch):
    settings = get_settings().model_copy(update={"COVER_LETTERS_DIR": ""})
    monkeypatch.setattr("app.config.config_files.get_settings", lambda: settings)

    response = save(client, "QA")

    assert response.status_code == 500
    assert "COVER_LETTERS_DIR" in response.json()["detail"]
