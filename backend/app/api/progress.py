"""Generate and read weekly progress reports."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.dependencies import get_progress_service
from app.contracts.progress import ProgressStorageError, ReportAlreadyRunning
from app.schemas.progress import ProgressReportResponse, ProgressStatusResponse, RefreshResponse
from app.services.progress.pipeline import ProgressReportService

router = APIRouter(prefix="/api/progress", tags=["progress"])

ServiceDep = Annotated[ProgressReportService, Depends(get_progress_service)]


def _unavailable(error: ProgressStorageError) -> HTTPException:
    return HTTPException(status_code=503, detail=str(error))


@router.get("/reports/latest", response_model=ProgressStatusResponse)
async def latest_report(service: ServiceDep, response: Response) -> ProgressStatusResponse:
    try:
        view = await service.status()
    except ProgressStorageError as error:
        raise _unavailable(error) from error
    response.headers["Cache-Control"] = "no-store"

    def shown(record):
        return ProgressReportResponse.of(record) if record else None

    return ProgressStatusResponse(
        latest=shown(view.latest), running=shown(view.running), failed=shown(view.failed)
    )


@router.post("/reports", response_model=RefreshResponse)
async def refresh_report(service: ServiceDep, response: Response) -> RefreshResponse:
    """Start a report for the last 7 days; returns the latest one when nothing changed."""
    try:
        outcome = await service.refresh()
    except ReportAlreadyRunning as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ProgressStorageError as error:
        raise _unavailable(error) from error
    response.status_code = 202 if outcome.started else 200
    return RefreshResponse(started=outcome.started, report=ProgressReportResponse.of(outcome.report))


@router.get("/reports", response_model=list[ProgressReportResponse])
async def report_history(
    service: ServiceDep, response: Response, limit: Annotated[int, Query(ge=1, le=52)] = 12
) -> list[ProgressReportResponse]:
    """Completed reports, newest first, for the progress chart."""
    try:
        history = await service.history(limit)
    except ProgressStorageError as error:
        raise _unavailable(error) from error
    response.headers["Cache-Control"] = "no-store"
    return [ProgressReportResponse.of(report) for report in history]
