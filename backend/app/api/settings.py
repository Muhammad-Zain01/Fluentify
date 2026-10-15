"""HTTP settings controller; persistence and provider behavior live in services."""

from dataclasses import asdict
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.dependencies import get_settings_service
from app.contracts.settings import InvalidVoice, SettingsChanges, SettingsError
from app.schemas.settings import SettingsResponse, SettingsUpdate, VoicePreviewRequest, VoicesResponse
from app.services.settings import SettingsService

router = APIRouter(prefix="/api/settings", tags=["settings"])


SettingsDep = Annotated[SettingsService, Depends(get_settings_service)]


def _http_error(error: SettingsError) -> HTTPException:
    return HTTPException(status_code=422 if isinstance(error, InvalidVoice) else 503, detail=str(error))


@router.get("", response_model=SettingsResponse)
async def get_settings(service: SettingsDep, response: Response) -> SettingsResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return SettingsResponse(**asdict(service.snapshot()))
    except SettingsError as error:
        raise _http_error(error) from error


@router.patch("", response_model=SettingsResponse)
async def update_settings(
    payload: SettingsUpdate, service: SettingsDep, response: Response
) -> SettingsResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return SettingsResponse(
            **asdict(await service.update(cast(SettingsChanges, payload.model_dump(exclude_unset=True))))
        )
    except SettingsError as error:
        raise _http_error(error) from error


@router.get("/voices", response_model=VoicesResponse)
async def list_voices(service: SettingsDep) -> VoicesResponse:
    try:
        return VoicesResponse(voices=await service.voices())
    except SettingsError as error:
        raise _http_error(error) from error


@router.post(
    "/voice-preview",
    response_class=Response,
    responses={
        200: {"content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}}},
    },
)
async def voice_preview(payload: VoicePreviewRequest, service: SettingsDep) -> Response:
    try:
        audio = await service.preview(voice=payload.voice, text=payload.text)
    except SettingsError as error:
        raise _http_error(error) from error
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
