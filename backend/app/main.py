"""FastAPI transport setup; application resources are owned by bootstrap."""

from asyncpg import PostgresError
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app import settings
from app.api.ai_settings import router as ai_settings_router
from app.api.dashboard import router as dashboard_router
from app.api.lessons import router as lessons_router
from app.api.memory import router as memory_router
from app.api.progress import router as progress_router
from app.api.settings import router as settings_router
from app.api.vocabulary import router as vocabulary_router
from app.api.voice import router as voice_router
from app.bootstrap import lifespan
from app.lib.database import get_db


def create_app() -> FastAPI:
    app = FastAPI(title="English Learning Voice API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.FRONTEND_ORIGINS,
        allow_credentials=True,
        allow_methods=["POST", "GET", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.include_router(voice_router)
    app.include_router(vocabulary_router)
    app.include_router(memory_router)
    app.include_router(progress_router)
    app.include_router(settings_router)
    app.include_router(ai_settings_router)
    app.include_router(dashboard_router)
    app.include_router(lessons_router)

    @app.get("/health")
    async def health(session: AsyncSession = Depends(get_db)) -> dict[str, str]:
        try:
            await session.execute(text("SELECT 1"))
        except (SQLAlchemyError, PostgresError, OSError, TimeoutError):
            raise HTTPException(status_code=503, detail="Database unavailable.") from None
        return {"status": "ok"}

    return app


app = create_app()
