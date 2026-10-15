"""HTTP controller for the small dashboard usage contract."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.dependencies import get_usage_reader
from app.lib.llm.openrouter_usage import OpenRouterCredits, OpenRouterUsageClient, OpenRouterUsageError
from app.schemas.dashboard import DashboardCreditsResponse

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


UsageDep = Annotated[OpenRouterUsageClient, Depends(get_usage_reader)]


@router.get("/openrouter-credits", response_model=DashboardCreditsResponse)
async def openrouter_credits(reader: UsageDep, response: Response) -> DashboardCreditsResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        credits: OpenRouterCredits = await reader.get_credits()
    except OpenRouterUsageError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return DashboardCreditsResponse(
        creditsRemaining=credits.credits_remaining,
        creditsUsed=credits.credits_used,
    )
