"""HTTP settings controller; persistence and provider behavior live in services."""

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request, Response

from app.domain.settings import InvalidVoice, SettingsError
from app.schemas.settings import SettingsResponse, SettingsUpdate, VoicePreviewRequest, VoicesResponse
from app.services.settings import SettingsService

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _service(request: Request) -> SettingsService:
    service = getattr(request.app.state, "settings_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Settings are unavailable.")
    return service


def _http_error(error: SettingsError) -> HTTPException:
    return HTTPException(status_code=422 if isinstance(error, InvalidVoice) else 503, detail=str(error))


@router.get("", response_model=SettingsResponse)
async def get_settings(request: Request, response: Response) -> SettingsResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return SettingsResponse(**asdict(_service(request).snapshot()))
    except SettingsError as error:
        raise _http_error(error) from error


@router.patch("", response_model=SettingsResponse)
async def update_settings(payload: SettingsUpdate, request: Request, response: Response) -> SettingsResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return SettingsResponse(**asdict(await _service(request).update(payload)))
    except SettingsError as error:
        raise _http_error(error) from error


@router.get("/voices", response_model=VoicesResponse)
async def list_voices(request: Request) -> VoicesResponse:
    try:
        return VoicesResponse(voices=await _service(request).voices())
    except SettingsError as error:
        raise _http_error(error) from error


@router.post("/voice-preview", response_class=Response, responses={
    200: {"content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}}},
})
async def voice_preview(payload: VoicePreviewRequest, request: Request) -> Response:
    try:
        audio = await _service(request).preview(payload)
    except SettingsError as error:
        raise _http_error(error) from error
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
