import os
from contextlib import asynccontextmanager

import httpx
from asyncpg import PostgresError
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app import settings
from app.api.dashboard import router as dashboard_router
from app.api.settings import router as settings_router
from app.api.vocabulary import router as vocabulary_router
from app.api.voice import router as voice_router
from app.controllers.session_registry import SessionRegistry
from app.services import dependencies
from app.lib.logger import app_logger
from app.lib.database import engine, get_db, session_factory
from app.services.openrouter_usage import OpenRouterUsageService
from app.services.session_persistence import SessionPersistence
from app.services.vocabulary import VocabularyStore
from app.services.settings import SettingsService
from app.services.settings_store import SettingsStore


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app_logger.configure()
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        runtime = dependencies.VoiceProviderRuntime()
        dashboard_client = httpx.AsyncClient(
            timeout=httpx.Timeout(10, connect=3),
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
        )
        try:
            try:
                await runtime.start()
            except Exception as error:
                raise RuntimeError(f"Voice backend could not start: {error}") from error
            settings_service = SettingsService(SettingsStore(session_factory), runtime,
                                               default_voice=settings.KOKORO_VOICE)
            try:
                await settings_service.load()
            except Exception as error:
                raise RuntimeError(f"Learner settings could not load: {error}") from error
            app.state.settings_service = settings_service
            app.state.voice_deps = runtime.dependencies(settings_service.snapshot)
            app.state.session_registry = SessionRegistry()
            app.state.session_persistence = SessionPersistence(session_factory)
            app.state.vocabulary_store = VocabularyStore(session_factory)
            app.state.openrouter_usage_service = OpenRouterUsageService(dashboard_client)
            yield
        finally:
            try:
                await runtime.close()
            finally:
                try:
                    await dashboard_client.aclose()
                finally:
                    await engine.dispose()

    app = FastAPI(title="English Learning Voice API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.FRONTEND_ORIGINS,
        allow_credentials=True,
        allow_methods=["POST", "GET", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.include_router(voice_router)
    app.include_router(vocabulary_router)
    app.include_router(settings_router)
    app.include_router(dashboard_router)

    @app.get("/health")
    async def health(session: AsyncSession = Depends(get_db)) -> dict[str, str]:
        try:
            await session.execute(text("SELECT 1"))
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError):
            raise HTTPException(status_code=503, detail="Database unavailable.") from None
        return {"status": "ok"}

    return app


app = create_app()
