"""Capture pipeline route — POST /capture."""
from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import get_current_user
from lib.capture_pipeline import run_capture
from lib.client_models import CaptureRequest, CaptureResponse

router = APIRouter(prefix="/capture", tags=["capture"])


@router.post("", response_model=CaptureResponse)
async def capture(
    request: CaptureRequest,
    user_id: str = Depends(get_current_user),
) -> CaptureResponse:
    try:
        return await run_capture(request, user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
