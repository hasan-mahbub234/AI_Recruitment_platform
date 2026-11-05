import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.dependencies import DbSession
from app.core.exceptions import ServiceUnavailableError, register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import RequestContextMiddleware
from app.database.session import engine

logger = logging.getLogger(__name__)

API_V1_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("Application starting", extra={"environment": settings.ENVIRONMENT})
    yield
    await engine.dispose()
    logger.info("Application shut down")


def build_api_router() -> APIRouter:
    """All versioned business endpoints. Module routers are included here."""
    return APIRouter(prefix=API_V1_PREFIX)


def create_app() -> FastAPI:
    setup_logging(settings.LOG_LEVEL, json_logs=settings.is_production)

    app = FastAPI(
        title=settings.APPLICATION_NAME,
        debug=settings.DEBUG_MODE,
        lifespan=lifespan,
    )

    register_exception_handlers(app)
    if settings.CORS_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID"],
        )
    # Added last so it is the outermost middleware and wraps every request.
    app.add_middleware(RequestContextMiddleware)

    @app.get("/health", tags=["Health"])
    async def health_check() -> dict[str, str]:
        return {"status": "healthy", "service": settings.APPLICATION_NAME}

    @app.get("/health/database", tags=["Health"])
    async def database_health_check(db: DbSession) -> dict[str, str]:
        try:
            await db.execute(text("SELECT 1"))
        except (SQLAlchemyError, OSError) as exc:
            # Log the real reason; don't reveal connection details to the caller.
            logger.error("Database health check failed: %s", exc)
            raise ServiceUnavailableError("Database is unavailable.") from exc
        return {"status": "connected", "database": "PostgreSQL"}

    app.include_router(build_api_router())
    return app


app = create_app()
