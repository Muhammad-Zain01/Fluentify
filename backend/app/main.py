import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app.api.voice import router as voice_router
from app.services.stt import get_stt_service
from app.services.tts import get_tts_service
from app.settings import FRONTEND_ORIGIN


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    try:
        app.state.stt = await run_in_threadpool(get_stt_service)
        app.state.tts = await run_in_threadpool(get_tts_service)
    except Exception as error:
        raise RuntimeError(
            f"Could not load local voice models: {error} "
            "Run `python scripts/download_models.py` once (needs internet)."
        ) from error
    yield


app = FastAPI(title="English Learning Voice API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["POST", "GET"],
    allow_headers=["Content-Type"],
)
app.include_router(voice_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
