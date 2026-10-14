"""HTTP controller for the small dashboard usage contract."""

from fastapi import APIRouter, HTTPException, Request, Response

from app.schemas.dashboard import DashboardCreditsResponse
from app.services.openrouter_usage import OpenRouterCredits, OpenRouterUsageError, OpenRouterUsageService

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _usage_service(request: Request) -> OpenRouterUsageService:
    service = getattr(request.app.state, "openrouter_usage_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Dashboard credits are unavailable.")
    return service


@router.get("/openrouter-credits", response_model=DashboardCreditsResponse)
async def openrouter_credits(request: Request, response: Response) -> DashboardCreditsResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        credits: OpenRouterCredits = await _usage_service(request).get_credits()
    except OpenRouterUsageError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return DashboardCreditsResponse(
        creditsRemaining=credits.credits_remaining,
        creditsUsed=credits.credits_used,
    )
