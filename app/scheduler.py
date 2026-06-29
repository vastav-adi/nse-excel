"""APScheduler wiring for the periodic NSE poll."""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import settings
from app.database import SessionLocal
from app.service import fetch_all_symbols

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None

JOB_ID = "fetch_nse_option_chain"


def _poll_job() -> None:
    logger.info("running scheduled NSE poll for %s", settings.symbols)
    try:
        results = fetch_all_symbols(SessionLocal)
        logger.info("poll complete: %d symbol(s) stored", len(results))
    except Exception:  # noqa: BLE001 - never let a job crash the scheduler
        logger.exception("scheduled poll failed")


def start_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler and _scheduler.running:
        return _scheduler

    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        _poll_job,
        trigger="interval",
        minutes=settings.fetch_interval_minutes,
        id=JOB_ID,
        max_instances=1,
        coalesce=True,
        next_run_time=None,  # don't fire immediately on startup
    )
    _scheduler.start()
    logger.info(
        "scheduler started: every %d min", settings.fetch_interval_minutes
    )
    return _scheduler


def shutdown_scheduler() -> None:
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("scheduler stopped")
    _scheduler = None
