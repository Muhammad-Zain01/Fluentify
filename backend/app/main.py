import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import settings
from app.api.voice import router as voice_router
from app.controllers.session_registry import SessionRegistry
from app.services import dependencies
from app.lib.logger import app_logger


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app_logger.configure()
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        runtime = dependencies.VoiceProviderRuntime()
        try:
            await runtime.start()
        except Exception as error:
            raise RuntimeError(f"Voice backend could not start: {error}") from error
        try:
            app.state.voice_deps = runtime.dependencies()
            app.state.session_registry = SessionRegistry()
            yield
        finally:
            await runtime.close()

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
