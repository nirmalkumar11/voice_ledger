"""FastAPI application entrypoint, startup seeding, CORS, and global error handling."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db import Base, SessionLocal, engine
from app.routers import bills, catalog, customers, parse, summary, stt
from app.schemas import HealthResponse
from app.seed import seed_database
from app.services.bills_service import ensure_schema_and_backfill

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("awaaz_khata")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema and seed initial data on startup."""
    Base.metadata.create_all(bind=engine)
    ensure_schema_and_backfill(engine, SessionLocal)
    settings = get_settings()
    if settings.seed_on_start:
        db = SessionLocal()
        try:
            seed_database(db)
        finally:
            db.close()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title="Awaaz Khata Backend",
        description="Voice-first billing and credit (udhaar) ledger API for kirana shops.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """Return safe JSON error envelope without leaking stack traces."""
        logger.exception("Unhandled error processing %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "code": "internal_error",
                "message": "An unexpected internal error occurred.",
                "speak_text": "Kuch technical dikkat aayi hai, kripya dobara try karein.",
            },
        )

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    def health_check() -> HealthResponse:
        """Health check endpoint reporting service and optional LLM status."""
        return HealthResponse(status="ok", llm_enabled=get_settings().llm_enabled)

    app.include_router(parse.router)
    app.include_router(bills.router)
    app.include_router(catalog.router)
    app.include_router(customers.router)
    app.include_router(summary.router)
    app.include_router(stt.router)

    return app


app = create_app()
