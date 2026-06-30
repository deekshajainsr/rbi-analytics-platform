"""
main.py
=======
FastAPI application factory for the RBI Analytics Platform.

Start with:
    uvicorn api.main:app --reload --port 8000

Or via the helper script:
    python scripts/start_api.py
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.dependencies import init_engine
from api.routers import banks, growth, health, kpi, market_share, productivity, rankings, trends

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "database.yaml"


# ---------------------------------------------------------------------------
# Lifespan: create engine on startup, dispose on shutdown
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting RBI Analytics API — connecting to database…")
    engine = init_engine(config_path=_CONFIG_PATH)
    logger.info("Database engine ready: %s", engine.url.render_as_string(hide_password=True))
    yield
    engine.dispose()
    logger.info("Database engine disposed.")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    app = FastAPI(
        title="RBI Analytics API",
        description=(
            "REST API for RBI payment system statistics — banks, KPIs, "
            "market share, growth, productivity, rankings, and trends."
        ),
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS — allow all origins in development; restrict in production
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(health.router)
    app.include_router(banks.router)
    app.include_router(kpi.router)
    app.include_router(market_share.router)
    app.include_router(growth.router)
    app.include_router(productivity.router)
    app.include_router(rankings.router)
    app.include_router(trends.router)

    return app


app = create_app()
