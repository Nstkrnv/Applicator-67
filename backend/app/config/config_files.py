"""Reads the config files named by ``config/.env``.

Callers pass the ``.env`` key, never a file name: ``load_candidate_profile()``
asks for ``CANDIDATE_PROFILE`` and gets whatever that key points at. Files are
read on every request rather than cached, so editing the profile or the prompt
takes effect without restarting the server.
"""

import json
from pathlib import Path
from typing import Any, NamedTuple

from app.config.settings import get_settings


class ConfigFileError(RuntimeError):
    """A config file named in ``config/.env`` is missing, empty or unreadable."""


def path_for(env_key: str) -> Path:
    """Absolute path for a ``config/.env`` key, e.g. ``CANDIDATE_PROFILE``.

    Names in that file are bare, so they are read relative to the directory
    ``.env`` itself lives in. An absolute path, or one starting with ``~``, is
    honoured as written -- which is how a service-account key can be kept
    outside the repository.
    """
    settings = get_settings()
    file_name = getattr(settings, env_key, None)

    if not isinstance(file_name, str) or not file_name.strip():
        raise ConfigFileError(
            f"{env_key} is not set in config/.env. "
            f"Copy the key from config-templates/.env and give it a file name."
        )

    path = Path(file_name.strip()).expanduser()
    return path if path.is_absolute() else settings.config_dir / path


def read_text(env_key: str) -> str:
    """Contents of the file ``env_key`` points at, blaming that key on failure."""
    path = path_for(env_key)

    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ConfigFileError(
            f"{env_key} in config/.env points at {path}, which does not exist."
        ) from error
    except OSError as error:
        raise ConfigFileError(f"Could not read {env_key} ({path}): {error}") from error


def read_json(env_key: str) -> Any:
    """Parsed JSON from the file ``env_key`` points at."""
    raw = read_text(env_key)

    try:
        return json.loads(raw)
    except json.JSONDecodeError as error:
        raise ConfigFileError(f"{env_key} ({path_for(env_key)}) is not valid JSON: {error}") from error


def load_candidate_profile() -> dict[str, Any]:
    """The CV the cover letter is written from."""
    profile = read_json("CANDIDATE_PROFILE")

    if not isinstance(profile, dict):
        raise ConfigFileError("CANDIDATE_PROFILE must contain a JSON object.")

    return profile


def load_cover_letter_rules() -> str:
    """The predetermined rules, passed to the model verbatim."""
    rules = read_text("COVER_LETTER_PROMPT").strip()

    if not rules:
        raise ConfigFileError(f"COVER_LETTER_PROMPT ({path_for('COVER_LETTER_PROMPT')}) is empty.")

    return rules


def load_parser_prompt() -> str:
    """The fallback parser's instructions, passed to the model verbatim."""
    prompt = read_text("PARSER_PROMPT").strip()

    if not prompt:
        raise ConfigFileError(f"PARSER_PROMPT ({path_for('PARSER_PROMPT')}) is empty.")

    return prompt


def load_required_parser_fields() -> list[str]:
    """Fields a complete parse must produce.

    This is the whole list, ``url`` included. ``url`` is still required of a
    parse -- it just cannot be the LLM's job, since it comes from the address
    bar. Dropping it is the caller's business; see
    ``llm_parser_service.fields_the_model_may_resolve``.
    """
    fields = read_json("REQUIRED_PARSER_FIELDS")

    if not isinstance(fields, list) or not all(isinstance(field, str) for field in fields):
        raise ConfigFileError("REQUIRED_PARSER_FIELDS must contain a JSON array of strings.")

    if not fields:
        raise ConfigFileError(
            f"REQUIRED_PARSER_FIELDS ({path_for('REQUIRED_PARSER_FIELDS')}) is empty."
        )

    return fields


def load_log_fields() -> list[str]:
    """The ledger's columns, in the order they are written.

    This list is the whole definition of the sheet's shape: the row built for
    an application has one cell per entry here, in this order, and nothing in
    the code names a column. Adding one is an edit to this file alone --
    provided the name is one an application actually carries, which
    ``application_service.log_columns`` is what checks.
    """
    fields = read_json("LOG_FIELDS")

    if not isinstance(fields, list) or not all(isinstance(field, str) for field in fields):
        raise ConfigFileError("LOG_FIELDS must contain a JSON array of strings.")

    if not fields:
        raise ConfigFileError(f"LOG_FIELDS ({path_for('LOG_FIELDS')}) is empty.")

    repeated = sorted({field for field in fields if fields.count(field) > 1})
    if repeated:
        raise ConfigFileError(
            f"LOG_FIELDS ({path_for('LOG_FIELDS')}) lists {repeated} more than once; "
            f"each column is written exactly once."
        )

    return fields


class GoogleSheetsTarget(NamedTuple):
    """Which spreadsheet, and which worksheet inside it, the ledger lives in."""

    spreadsheet_id: str
    worksheet_name: str


def load_google_sheets_target() -> GoogleSheetsTarget:
    """Where to write, from the file ``GOOGLE_SHEETS_CONFIG`` points at."""
    config = read_json("GOOGLE_SHEETS_CONFIG")

    if not isinstance(config, dict):
        raise ConfigFileError("GOOGLE_SHEETS_CONFIG must contain a JSON object.")

    target = GoogleSheetsTarget(
        spreadsheet_id=str(config.get("spreadsheetId") or "").strip(),
        worksheet_name=str(config.get("worksheetName") or "").strip(),
    )

    blank = [
        key
        for key, value in (
            ("spreadsheetId", target.spreadsheet_id),
            ("worksheetName", target.worksheet_name),
        )
        if not value
    ]
    if blank:
        raise ConfigFileError(
            f"GOOGLE_SHEETS_CONFIG ({path_for('GOOGLE_SHEETS_CONFIG')}) leaves {blank} blank."
        )

    return target


def load_google_credentials() -> dict[str, Any]:
    """The service-account key, exactly as Google issued it.

    Read here and handed straight to the signer. Nothing in this file, and
    nothing downstream of it, logs the contents -- ``private_key`` is in there.
    """
    raw = read_text("GOOGLE_CREDENTIALS_PATH").strip()

    if not raw:
        raise ConfigFileError(
            f"GOOGLE_CREDENTIALS_PATH ({path_for('GOOGLE_CREDENTIALS_PATH')}) is empty. "
            f"Create a service account in the Google Cloud console, download its JSON key "
            f"into that file, and share the spreadsheet with the account's email address."
        )

    try:
        credentials = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ConfigFileError(
            f"GOOGLE_CREDENTIALS_PATH ({path_for('GOOGLE_CREDENTIALS_PATH')}) is not valid JSON: "
            f"{error}"
        ) from error

    if not isinstance(credentials, dict):
        raise ConfigFileError("GOOGLE_CREDENTIALS_PATH must contain a JSON object.")

    absent = [key for key in ("client_email", "private_key", "token_uri") if not credentials.get(key)]
    if absent:
        raise ConfigFileError(
            f"GOOGLE_CREDENTIALS_PATH ({path_for('GOOGLE_CREDENTIALS_PATH')}) is missing {absent}. "
            f"It should be the service-account key file, not an OAuth client secret."
        )

    return credentials
