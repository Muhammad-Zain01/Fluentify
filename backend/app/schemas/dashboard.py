"""Dashboard HTTP contracts."""

from pydantic import BaseModel, ConfigDict, Field


class DashboardCreditsResponse(BaseModel):
    """The deliberately small credit contract exposed to the dashboard."""

    model_config = ConfigDict(populate_by_name=True, frozen=True)

    credits_remaining: float = Field(alias="creditsRemaining", ge=0)
    credits_used: float = Field(alias="creditsUsed", ge=0)
