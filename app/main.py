"""FastAPI application entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.config import settings
from app.scheduler import shutdown_scheduler, start_scheduler

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.enable_scheduler:
        start_scheduler()
    else:
        logger.info("scheduler disabled via ENABLE_SCHEDULER=false")
    try:
        yield
    finally:
        shutdown_scheduler()


app = FastAPI(
    title="NSE Option Chain Tracker",
    description="Polls NSE option chain data and exposes it over REST.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(router, prefix="/api/v1")


@app.get("/health", tags=["meta"])
def health():
    return {
        "status": "ok",
        "symbols": settings.symbols,
        "fetch_interval_minutes": settings.fetch_interval_minutes,
        "scheduler_enabled": settings.enable_scheduler,
    }
