"""
main.py - FastAPI application entrypoint with lifespan and routers (T3.2).
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.logging_config import setup_logging
from app.middleware import RequestContextMiddleware
from app.errors import (
    AppError,
    app_error_handler,
    validation_error_handler,
    generic_exception_handler
)
from app.db import get_engine, close_engine
from app.routers import (
    health,
    analytics,
    accounts,
    loans,
    predictions,
    copilot
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: configure logging and verify DB connection pool
    setup_logging(settings.log_level)
    # Lazy engine initialization
    get_engine()
    yield
    # Shutdown: safely dispose DB connection pool
    close_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Business Analytics Copilot API",
        description="Production-grade, read-only analytics backend exposing verified KPIs, loan trouble risk models, and GenAI Copilot query engine.",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan
    )

    # 1. Logging and context middleware
    app.add_middleware(RequestContextMiddleware)

    # 2. CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"]
    )

    # 3. Exception handlers for uniform error envelope shape
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # 4. Include Routers
    app.include_router(health.router)
    app.include_router(analytics.router)
    app.include_router(accounts.router)
    app.include_router(loans.router)
    app.include_router(predictions.router)
    app.include_router(copilot.router)

    return app


app = create_app()
