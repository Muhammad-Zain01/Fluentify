"""HTTP controller for the dashboard: every section in one read."""

from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.dependencies import get_dashboard_service
from app.contracts.dashboard import DashboardStorageError
from app.contracts.lessons import LessonStorageError
from app.contracts.memory import MemoryStorageError
from app.contracts.progress import ProgressStorageError
from app.contracts.settings import SettingsError
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard import DashboardService

router = APIRouter(prefix="/api", tags=["dashboard"])

ServiceDep = Annotated[DashboardService, Depends(get_dashboard_service)]
_ERRORS = (DashboardStorageError, LessonStorageError, MemoryStorageError, ProgressStorageError, SettingsError)


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(status_code=422, detail="Unknown time zone.") from None


@router.get("/dashboard", response_model=DashboardResponse)
async def dashboard(
    service: ServiceDep,
    response: Response,
    tz: Annotated[str, Query(max_length=64, description="The learner's IANA time zone.")] = "UTC",
    weeks: Annotated[int, Query(ge=1, le=12)] = 8,
) -> DashboardResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        overview = await service.overview(zone=_zone(tz), weeks=weeks)
    except _ERRORS as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return DashboardResponse.of(overview)
