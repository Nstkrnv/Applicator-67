"""``POST /cover-letter``, ``GET /cover-letter/locales`` and ``POST /cover-letter/pdf``."""

import base64
import binascii

from fastapi import APIRouter, HTTPException, Query, status

from app.clients.llm_client import LlmError
from app.config.config_files import (
    ConfigFileError,
    UnknownLocaleError,
    available_cover_letter_locales,
)
from app.schemas.cover_letter import (
    CoverLetterLocalesResponse,
    CoverLetterPdfRequest,
    CoverLetterPdfResponse,
    CoverLetterResponse,
)
from app.schemas.vacancy import Vacancy
from app.services.cover_letter_file_service import CoverLetterFileError, save_cover_letter_pdf
from app.services.cover_letter_service import generate_cover_letter

router = APIRouter(tags=["cover-letter"])


@router.post("/cover-letter/pdf", response_model=CoverLetterPdfResponse)
async def save_cover_letter_pdf_file(request: CoverLetterPdfRequest) -> CoverLetterPdfResponse:
    """Save the rendered PDF as ``Korneva_<role>.pdf`` in ``COVER_LETTERS_DIR``.

    The browser can only download into its own Downloads folder, so the file is
    written here instead. A name already taken gets ``_1``, ``_2``, ... appended.
    """
    try:
        pdf = base64.b64decode(request.pdf_base64, validate=True)
    except (binascii.Error, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The cover-letter PDF was not valid base64.",
        ) from error

    try:
        path = save_cover_letter_pdf(pdf, request.role)
    except CoverLetterFileError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    except ConfigFileError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(error)
        ) from error
    except OSError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Could not save the cover-letter PDF: {error}",
        ) from error

    return CoverLetterPdfResponse(path=str(path), file_name=path.name)


@router.get("/cover-letter/locales", response_model=CoverLetterLocalesResponse)
async def list_cover_letter_locales() -> CoverLetterLocalesResponse:
    """The languages a cover letter can be asked for, as ``config/`` has them.

    The extension calls this before showing its language buttons, so that
    neither side has to be redeployed when a prompt file is added.
    """
    try:
        locales = available_cover_letter_locales()
    except ConfigFileError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(error)
        ) from error

    return CoverLetterLocalesResponse(locales=locales)


@router.post("/cover-letter", response_model=CoverLetterResponse)
async def create_cover_letter(
    vacancy: Vacancy,
    # A query parameter, so the body stays exactly the vacancy: the prompt
    # builder serialises whatever the body holds, and a locale sitting in there
    # would be handed to the model as one of the vacancy's own fields.
    #
    # Required, with no default. Spelling one here -- "en" -- would be the one
    # locale the backend knew by name, and it would keep working after the file
    # behind it was renamed.
    locale: str = Query(
        min_length=1,
        # Long enough for any language tag, short enough that a bad request
        # cannot put an essay into the error message quoting it back.
        max_length=40,
        description="One of the locales from GET /cover-letter/locales.",
    ),
) -> CoverLetterResponse:
    """Generate a cover letter for the vacancy currently shown in the panel."""
    try:
        cover_letter = await generate_cover_letter(vacancy, locale)
    except UnknownLocaleError as error:
        # The caller asked for a language that is not on offer -- their choice
        # to correct, so it is a bad request rather than a broken server. The
        # message lists what there is. Ordered before ConfigFileError, which it
        # subclasses.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)
        ) from error
    except ConfigFileError as error:
        # Backend misconfiguration, not a bad request — say so plainly, since
        # the message names the file to fix.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(error)
        ) from error
    except LlmError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)
        ) from error

    return CoverLetterResponse(cover_letter=cover_letter)
