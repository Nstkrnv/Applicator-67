"""``POST /cover-letter``."""

from fastapi import APIRouter, HTTPException, status

from app.clients.llm_client import LlmError
from app.config.config_files import ConfigFileError
from app.schemas.cover_letter import CoverLetterResponse
from app.schemas.vacancy import Vacancy
from app.services.cover_letter_service import generate_cover_letter

router = APIRouter(tags=["cover-letter"])


@router.post("/cover-letter", response_model=CoverLetterResponse)
async def create_cover_letter(vacancy: Vacancy) -> CoverLetterResponse:
    """Generate a cover letter for the vacancy currently shown in the panel."""
    try:
        cover_letter = await generate_cover_letter(vacancy)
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
