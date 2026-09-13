"""The one place the backend talks to Google Sheets.

Credentials come from ``config/`` via :mod:`app.config.config_files` -- never
from a request, and never from the extension.

Authentication is the service-account flow done by hand: google-auth signs a
JWT with the private key, httpx exchanges it for an access token, and the token
is reused until it is nearly expired. google-auth can do the exchange itself,
but only through a synchronous transport that would want ``requests`` and a
worker thread on every call; signing is the part that actually needs the
library, so that is the only part borrowed.
"""

import logging
import re
import time
from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

import httpx
from google.auth import crypt, jwt

from app.config.config_files import load_google_credentials, load_google_sheets_target

logger = logging.getLogger(__name__)

SHEETS_API_ROOT = "https://sheets.googleapis.com/v4/spreadsheets"
SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets"

#: Google caps a self-signed assertion at an hour, and issues tokens that last
#: about as long. Refreshing a minute early keeps a token from expiring in
#: flight.
ASSERTION_LIFETIME_SECONDS = 3600
TOKEN_REFRESH_MARGIN_SECONDS = 60

REQUEST_TIMEOUT_SECONDS = 30.0

#: Values are stored as the strings they are handed. ``USER_ENTERED`` would let
#: Sheets guess -- reading a description that opens with "=" as a formula, or a
#: role like "1/2 time" as a date. A ledger wants what was written.
VALUE_INPUT_OPTION = "RAW"

#: ``updatedRange`` comes back as ``'Applications'!A7:E7``; the first row
#: number in it is the row that was appended.
_ROW_IN_RANGE = re.compile(r"![A-Z]+(\d+)")

_access_token: str | None = None
_access_token_expires_at: float = 0.0


class GoogleSheetsError(RuntimeError):
    """Sheets could not be reached, or refused what was asked of it."""


def _http_client() -> httpx.AsyncClient:
    """A client for one call.

    Per call rather than per process: an ``AsyncClient`` belongs to the event
    loop it was created in, and logging an application is a handful of requests
    a day, so there is no connection to be saved worth that complication. Tests
    replace this to answer without a network.
    """
    return httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS)


def forget_access_token() -> None:
    """Drop the cached token, so the next call mints a fresh one."""
    global _access_token, _access_token_expires_at
    _access_token, _access_token_expires_at = None, 0.0


async def get_rows() -> list[list[str]]:
    """Every row of the configured worksheet, as text.

    Sheets trims trailing empty cells, so the rows come back ragged: one whose
    last columns are blank is shorter than the header. Callers index
    defensively rather than assuming a rectangle.
    """
    target = load_google_sheets_target()

    body = await _call(
        "GET",
        f"/{quote(target.spreadsheet_id, safe='')}/values/{_range_for(target.worksheet_name)}",
        params={"majorDimension": "ROWS"},
    )

    rows = body.get("values") or []
    if not isinstance(rows, list):
        raise GoogleSheetsError("Google Sheets returned values that were not a list of rows.")

    return [[str(cell) for cell in row] for row in rows]


async def append_row(values: Sequence[str]) -> int | None:
    """Append one row after the last used row, and return its row number.

    ``None`` means the append succeeded but Sheets did not say where -- worth
    reporting as "written, position unknown" rather than as a failure.
    """
    target = load_google_sheets_target()

    body = await _call(
        "POST",
        f"/{quote(target.spreadsheet_id, safe='')}/values/{_range_for(target.worksheet_name)}:append",
        params={"valueInputOption": VALUE_INPUT_OPTION, "insertDataOption": "INSERT_ROWS"},
        json={"values": [list(values)]},
    )

    updated_range = (body.get("updates") or {}).get("updatedRange")
    match = _ROW_IN_RANGE.search(updated_range) if isinstance(updated_range, str) else None
    return int(match.group(1)) if match else None


def _range_for(worksheet_name: str) -> str:
    """The whole worksheet in A1 notation, ready to sit in a URL path.

    A sheet name is quoted with single quotes, and a single quote inside it is
    written twice -- so ``Bob's jobs`` becomes ``'Bob''s jobs'``.
    """
    quoted = worksheet_name.replace("'", "''")
    return quote(f"'{quoted}'", safe="")


async def _call(
    method: str,
    path: str,
    *,
    params: dict[str, str] | None = None,
    json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One authenticated Sheets call, with its failures named."""
    async with _http_client() as client:
        token = await _access_token_for(client)

        try:
            response = await client.request(
                method,
                f"{SHEETS_API_ROOT}{path}",
                params=params,
                json=json,
                headers={"Authorization": f"Bearer {token}"},
            )
        except httpx.HTTPError as error:
            raise GoogleSheetsError(f"Could not reach Google Sheets: {error}") from error

        return _body_of(response, "Google Sheets")


async def _access_token_for(client: httpx.AsyncClient) -> str:
    """A cached access token, minted from the service-account key when stale."""
    global _access_token, _access_token_expires_at

    if _access_token and time.monotonic() < _access_token_expires_at:
        return _access_token

    credentials = load_google_credentials()

    try:
        response = await client.post(
            credentials["token_uri"],
            data={
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": _signed_assertion(credentials),
            },
        )
    except httpx.HTTPError as error:
        raise GoogleSheetsError(f"Could not reach Google's token endpoint: {error}") from error

    body = _body_of(response, "Google")

    token = body.get("access_token")
    if not isinstance(token, str) or not token:
        raise GoogleSheetsError("Google returned no access token.")

    expires_in = body.get("expires_in")
    lifetime = expires_in if isinstance(expires_in, int) else ASSERTION_LIFETIME_SECONDS

    _access_token = token
    _access_token_expires_at = time.monotonic() + max(lifetime - TOKEN_REFRESH_MARGIN_SECONDS, 0)
    logger.info("Minted a Google access token, good for %ds", lifetime)
    return token


def _signed_assertion(credentials: dict[str, Any]) -> str:
    """The JWT that is traded for an access token, signed with the private key."""
    try:
        signer = crypt.RSASigner.from_service_account_info(credentials)
    except (KeyError, ValueError) as error:
        raise GoogleSheetsError(f"The service-account key could not be read: {error}") from error

    issued_at = int(time.time())
    payload = {
        "iss": credentials["client_email"],
        "scope": SHEETS_SCOPE,
        "aud": credentials["token_uri"],
        "iat": issued_at,
        "exp": issued_at + ASSERTION_LIFETIME_SECONDS,
    }

    return jwt.encode(signer, payload).decode("ascii")


def _body_of(response: httpx.Response, who: str) -> dict[str, Any]:
    """The JSON object ``response`` carries, or a named failure."""
    if response.status_code >= 400:
        raise GoogleSheetsError(f"{who} answered {response.status_code}: {_detail(response)}")

    try:
        body = response.json()
    except ValueError as error:
        raise GoogleSheetsError(f"{who} returned a response that was not JSON.") from error

    if not isinstance(body, dict):
        raise GoogleSheetsError(f"{who} returned a response that was not an object.")

    return body


def _detail(response: httpx.Response) -> str:
    """Google's own words for a failure, which usually say what to fix.

    A spreadsheet that was never shared with the service account and an API
    that was never enabled are both 403s, and only the message tells them
    apart -- so pass it through rather than replacing it with a status code.
    """
    try:
        body = response.json()
    except ValueError:
        body = None

    error = body.get("error") if isinstance(body, dict) else None

    # The Sheets API nests the message; the token endpoint returns a bare code
    # alongside a description.
    if isinstance(error, dict) and isinstance(error.get("message"), str):
        return error["message"]

    if isinstance(error, str):
        description = body.get("error_description")
        return f"{error}: {description}" if isinstance(description, str) else error

    return response.text.strip()[:300] or response.reason_phrase
