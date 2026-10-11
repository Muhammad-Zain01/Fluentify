import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import settings
from app.api.voice import router as voice_router
from app.controllers.voice_session import SessionRegistry
from app.services import providers


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        try:
            await providers.preload_selected_providers()
        except Exception as error:
            raise RuntimeError(f"Voice backend could not start: {error}") from error
        app.state.voice_deps = providers.VoiceDeps()
        app.state.session_registry = SessionRegistry()
        yield
        await providers.shutdown_providers()

    app = FastAPI(title="English Learning Voice API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.FRONTEND_ORIGINS,
        allow_credentials=True,
        allow_methods=["POST", "GET"],
        allow_headers=["Content-Type"],
    )
    app.include_router(voice_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
