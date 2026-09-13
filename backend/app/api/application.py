"""``POST /log-application`` -- one application into the Google Sheets ledger."""

from fastapi import APIRouter, HTTPException, status

from app.clients.google_sheets_client import GoogleSheetsError
from app.config.config_files import ConfigFileError
from app.schemas.application import ApplicationLogRequest, ApplicationLogResponse
from app.services.application_duplicate_service import DuplicateCheckError
from app.services.application_service import ApplicationRequestError, log_application

router = APIRouter(tags=["application"])


@router.post("/log-application", response_model=ApplicationLogResponse)
async def create_application_log(
    application: ApplicationLogRequest,
) -> ApplicationLogResponse:
    """Append the application to the ledger, unless it is already logged.

    A duplicate is not an error: the answer comes back ``200`` with
    ``duplicate`` set and ``row`` pointing at the entry that was already there,
    so the panel can say where it is rather than that something went wrong.
    """
    try:
        return await log_application(application)
    except ApplicationRequestError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    except (ConfigFileError, DuplicateCheckError) as error:
        # Backend misconfiguration, not a bad request -- and both messages name
        # the file and the key to fix.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(error)
        ) from error
    except GoogleSheetsError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)
        ) from error
