"""HTTP transport for AI provider settings and API keys."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.dependencies import get_ai_settings_service
from app.contracts.ai_settings import AiSettingsError, InvalidAiSetting, ModelKind
from app.domain.ai_settings import OPENAI_TTS_SHUTDOWN
from app.schemas.ai_settings import (
    AiPreferencesResponse,
    AiSettingsResponse,
    AiSettingsUpdate,
    ApiKeyRequest,
    CloudVoicePreviewRequest,
    KeyStatus,
    LocalSetupResponse,
    ModelOptionResponse,
    ModelsResponse,
)
from app.services.ai_settings import AiSettingsService

router = APIRouter(prefix="/api/settings/ai", tags=["settings"])

ServiceDep = Annotated[AiSettingsService, Depends(get_ai_settings_service)]


def _http_error(error: AiSettingsError) -> HTTPException:
    return HTTPException(status_code=422 if isinstance(error, InvalidAiSetting) else 503, detail=str(error))


def _response(
    service: AiSettingsService, response: Response, *, key_verified: bool | None = None
) -> AiSettingsResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        return AiSettingsResponse(
            keys={
                provider: KeyStatus(configured=hint is not None, hint=hint)
                for provider, hint in service.key_status().items()
            },
            preferences=AiPreferencesResponse(**asdict(service.snapshot())),
            search_by_meaning_available=service.search_by_meaning_available(),
            openai_speech_shutdown=OPENAI_TTS_SHUTDOWN,
            key_verified=key_verified,
        )
    except AiSettingsError as error:
        raise _http_error(error) from error


@router.get("", response_model=AiSettingsResponse)
async def get_ai_settings(service: ServiceDep, response: Response) -> AiSettingsResponse:
    return _response(service, response)


@router.patch("", response_model=AiSettingsResponse)
async def update_ai_settings(
    payload: AiSettingsUpdate, service: ServiceDep, response: Response
) -> AiSettingsResponse:
    try:
        await service.update(payload.model_dump(exclude_unset=True))
    except AiSettingsError as error:
        raise _http_error(error) from error
    return _response(service, response)


# PUT and DELETE are never "simple" cross-origin requests, so the browser checks
# the allowed origins before another website can change a key.
@router.put("/keys/{provider}", response_model=AiSettingsResponse)
async def save_api_key(
    provider: str, payload: ApiKeyRequest, service: ServiceDep, response: Response
) -> AiSettingsResponse:
    try:
        result = await service.save_key(provider, payload.api_key.get_secret_value())
    except AiSettingsError as error:
        raise _http_error(error) from error
    return _response(service, response, key_verified=result == "verified")


@router.delete("/keys/{provider}", response_model=AiSettingsResponse)
async def delete_api_key(provider: str, service: ServiceDep, response: Response) -> AiSettingsResponse:
    try:
        service.delete_key(provider)
    except AiSettingsError as error:
        raise _http_error(error) from error
    return _response(service, response)


@router.get("/local-setup", response_model=LocalSetupResponse)
async def get_local_setup(service: ServiceDep, response: Response) -> LocalSetupResponse:
    response.headers["Cache-Control"] = "no-store"
    return LocalSetupResponse(**asdict(await service.local_setup()))


@router.get("/models", response_model=ModelsResponse)
async def list_models(
    service: ServiceDep,
    provider: Annotated[str, Query(max_length=16)],
    kind: Annotated[ModelKind, Query()],
) -> ModelsResponse:
    try:
        options = await service.models(provider, kind)
    except AiSettingsError as error:
        raise _http_error(error) from error
    return ModelsResponse(
        models=[ModelOptionResponse(id=option.id, voices=list(option.voices)) for option in options]
    )


@router.post(
    "/voice-preview",
    response_class=Response,
    responses={200: {"content": {"audio/wav": {"schema": {"type": "string", "format": "binary"}}}}},
)
async def cloud_voice_preview(payload: CloudVoicePreviewRequest, service: ServiceDep) -> Response:
    try:
        audio = await service.preview(**payload.model_dump())
    except AiSettingsError as error:
        raise _http_error(error) from error
    return Response(content=audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})
