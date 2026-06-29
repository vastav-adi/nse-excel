"""REST API routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import crud
from app.config import settings
from app.database import SessionLocal, get_db
from app.nse_client import NSEError
from app.schemas import (
    FetchResult,
    OptionDataOut,
    SnapshotDetailOut,
    SnapshotOut,
    SymbolStatusOut,
)
from app.service import fetch_and_store

router = APIRouter()


@router.get("/symbols", response_model=list[str])
def get_symbols():
    """Symbols currently configured for polling."""
    return settings.symbols


@router.get("/status", response_model=list[SymbolStatusOut])
def get_status(db: Session = Depends(get_db)):
    """Latest snapshot summary per symbol."""
    return crud.list_symbol_status(db)


@router.get("/snapshots", response_model=list[SnapshotOut])
def get_snapshots(
    symbol: str | None = Query(default=None),
    limit: int = Query(default=50, le=500, ge=1),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """List snapshots, newest first."""
    return crud.list_snapshots(db, symbol=symbol, limit=limit, offset=offset)


@router.get("/snapshots/{snapshot_id}", response_model=SnapshotDetailOut)
def get_snapshot(snapshot_id: int, db: Session = Depends(get_db)):
    snap = crud.get_snapshot(db, snapshot_id)
    if not snap:
        raise HTTPException(status_code=404, detail="snapshot not found")
    return snap


@router.get(
    "/snapshots/{snapshot_id}/options", response_model=list[OptionDataOut]
)
def get_snapshot_options(
    snapshot_id: int,
    expiry: str | None = Query(default=None, description="e.g. 26-Jun-2026"),
    option_type: str | None = Query(default=None, pattern="^(CE|PE|ce|pe)$"),
    db: Session = Depends(get_db),
):
    if not crud.get_snapshot(db, snapshot_id):
        raise HTTPException(status_code=404, detail="snapshot not found")
    return crud.get_snapshot_options(
        db, snapshot_id, expiry=expiry, option_type=option_type
    )


@router.get(
    "/option-chain/{symbol}/latest", response_model=SnapshotDetailOut
)
def get_latest_chain(symbol: str, db: Session = Depends(get_db)):
    """Most recent stored option chain for a symbol."""
    snap = crud.get_latest_snapshot(db, symbol)
    if not snap:
        raise HTTPException(
            status_code=404, detail=f"no snapshots stored for {symbol.upper()}"
        )
    return snap


@router.post("/fetch/{symbol}", response_model=FetchResult)
def trigger_fetch(symbol: str, db: Session = Depends(get_db)):
    """Fetch a symbol from NSE on demand and store it."""
    try:
        return fetch_and_store(db, symbol)
    except NSEError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
