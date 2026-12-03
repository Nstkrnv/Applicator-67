"""Saves a rendered cover-letter PDF into the folder ``COVER_LETTERS_DIR`` names.

The file is called ``Korneva_<role>.pdf``. When that name is already taken in
the folder, the first free one of ``Korneva_<role>_1.pdf``,
``Korneva_<role>_2.pdf``, ... is used instead -- nothing already there is ever
overwritten.
"""

import re
from pathlib import Path

from app.config.config_files import ConfigFileError, path_for

#: Every file name starts with this, followed by ``_`` and the role.
FILE_NAME_PREFIX = "Korneva"

#: Used in place of the role when the vacancy has none.
FALLBACK_ROLE = "Cover_Letter"

#: Long enough to keep any real job title, short enough for Windows' 260-char paths.
MAX_ROLE_LENGTH = 100

#: The PDF the extension renders is a page or two of text, so a few kilobytes.
#: Anything near this is not a cover letter.
MAX_PDF_BYTES = 5 * 1024 * 1024

#: Characters Windows refuses in a file name, plus control characters.
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_SEPARATORS = re.compile(r"[\s_]+")


class CoverLetterFileError(ValueError):
    """The request did not carry something that can be saved as a PDF."""


def role_for_file_name(role: str | None) -> str:
    """``role`` made safe for a file name: ``Senior Engineer (m/w/d)`` -> ``Senior_Engineer_(m_w_d)``.

    Letters are kept as they are, accented and non-Latin included, since the
    folder is read by a person; only what Windows rejects is replaced.
    """
    cleaned = _FORBIDDEN.sub(" ", role or "")
    cleaned = _SEPARATORS.sub("_", cleaned.strip())[:MAX_ROLE_LENGTH]
    # Windows silently drops a trailing dot or space, which would make the
    # name on disk differ from the one checked for collisions.
    cleaned = cleaned.strip("._ ")
    return cleaned or FALLBACK_ROLE


def letters_dir() -> Path:
    """The folder from ``COVER_LETTERS_DIR``, created if it does not exist yet."""
    directory = path_for("COVER_LETTERS_DIR")

    if directory.exists() and not directory.is_dir():
        raise ConfigFileError(
            f"COVER_LETTERS_DIR in config/.env points at {directory}, which is a file, not a folder."
        )

    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ConfigFileError(
            f"Could not create COVER_LETTERS_DIR ({directory}): {error}"
        ) from error

    return directory


def save_cover_letter_pdf(pdf: bytes, role: str | None) -> Path:
    """Write ``pdf`` under the first free ``Korneva_<role>[_N].pdf`` name; return its path."""
    if not pdf.startswith(b"%PDF-"):
        raise CoverLetterFileError("The cover letter sent for saving is not a PDF.")

    if len(pdf) > MAX_PDF_BYTES:
        raise CoverLetterFileError(
            f"The cover-letter PDF is {len(pdf)} bytes, over the {MAX_PDF_BYTES}-byte limit."
        )

    directory = letters_dir()
    stem = f"{FILE_NAME_PREFIX}_{role_for_file_name(role)}"

    attempt = 0
    while True:
        suffix = "" if attempt == 0 else f"_{attempt}"
        path = directory / f"{stem}{suffix}.pdf"

        # "x" creates the file or fails if it exists, in one step -- so two
        # saves arriving together cannot both pick the same free name, and an
        # existing letter can never be truncated.
        try:
            with path.open("xb") as file:
                file.write(pdf)
        except FileExistsError:
            attempt += 1
            continue

        return path
