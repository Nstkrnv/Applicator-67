"""``POST /parser`` -- the LLM fallback for fields the extension could not parse."""

from fastapi import APIRouter, HTTPException, status

from app.clients.llm_client import LlmError
from app.config.config_files import ConfigFileError
from app.schemas.parser import ParserRequest, ParserResponse
from app.services.llm_parser_service import ParserRequestError, resolve_missing_fields

router = APIRouter(tags=["parser"])


@router.post(
    "/parser",
    response_model=ParserResponse,
    # Only the requested fields come back. A field that was asked about but
    # could not be resolved is present and null; one that was not asked about
    # is absent entirely.
    response_model_exclude_unset=True,
)
async def parse_missing_fields(request: ParserRequest) -> ParserResponse:
    """Resolve the vacancy fields the deterministic parsers left empty."""
    try:
        resolved = await resolve_missing_fields(request)
    except ParserRequestError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    except ConfigFileError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(error)
        ) from error
    except LlmError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)
        ) from error

    return ParserResponse(**resolved)
