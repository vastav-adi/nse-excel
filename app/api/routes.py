"""REST API routes."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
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


# --- Spreadsheet integration (Google Sheets IMPORTDATA / Excel Power Query) ---

def _num(v: float | None) -> str:
    """Render a numeric cell: empty string for None so spreadsheets read blanks."""
    return "" if v is None else str(v)


def _nearest_expiry(expiries: list[str]) -> str | None:
    """Pick the soonest non-past expiry (falls back to the earliest overall)."""
    parsed: list[tuple[datetime, str]] = []
    for e in expiries:
        try:
            parsed.append((datetime.strptime(e, "%d-%b-%Y"), e))
        except ValueError:
            continue
    if not parsed:
        return expiries[0] if expiries else None
    today = datetime.now(timezone.utc).replace(tzinfo=None)
    future = sorted(d for d, _ in parsed if d >= today.replace(hour=0, minute=0, second=0, microsecond=0))
    if future:
        target = future[0]
    else:
        target = min(d for d, _ in parsed)
    return next(e for d, e in parsed if d == target)


@router.get(
    "/option-chain/{symbol}/latest.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def get_latest_chain_csv(
    symbol: str,
    layout: str = Query(
        default="chain",
        pattern="^(chain|long)$",
        description="'chain' = wide CE|STRIKE|PE grid; 'long' = one row per leg.",
    ),
    expiry: str | None = Query(
        default=None,
        description="e.g. 26-Jun-2026. Chain layout defaults to the nearest expiry.",
    ),
    db: Session = Depends(get_db),
):
    """Latest option chain for a symbol as CSV.

    Consume from Google Sheets with
    `=IMPORTDATA("https://.../api/v1/option-chain/NIFTY/latest.csv")`
    or from Excel via Data > From Web (Power Query).
    """
    snap = crud.get_latest_snapshot(db, symbol)
    if not snap:
        raise HTTPException(
            status_code=404, detail=f"no snapshots stored for {symbol.upper()}"
        )

    options = snap.options
    if expiry:
        options = [o for o in options if o.expiry_date == expiry]

    fetched = snap.fetched_at.isoformat() if snap.fetched_at else ""
    underlying = _num(snap.underlying_value)
    buf = io.StringIO()
    writer = csv.writer(buf)

    if layout == "long":
        writer.writerow(
            [
                "symbol", "fetched_at", "underlying_value", "expiry_date",
                "strike_price", "option_type", "open_interest", "change_in_oi",
                "total_traded_volume", "implied_volatility", "last_price",
                "change", "bid_qty", "bid_price", "ask_qty", "ask_price",
            ]
        )
        for o in sorted(options, key=lambda x: (x.expiry_date, float(x.strike_price), x.option_type)):
            writer.writerow(
                [
                    snap.symbol, fetched, underlying, o.expiry_date,
                    _num(float(o.strike_price)), o.option_type,
                    _num(o.open_interest), _num(o.change_in_oi),
                    _num(o.total_traded_volume), _num(o.implied_volatility),
                    _num(o.last_price), _num(o.change), _num(o.bid_qty),
                    _num(o.bid_price), _num(o.ask_qty), _num(o.ask_price),
                ]
            )
    else:  # chain (wide) layout
        if not expiry:
            chosen = _nearest_expiry(sorted({o.expiry_date for o in options}))
            if chosen:
                options = [o for o in options if o.expiry_date == chosen]

        # Pair CE and PE by strike.
        strikes: dict[float, dict[str, object]] = {}
        for o in options:
            row = strikes.setdefault(float(o.strike_price), {})
            row[o.option_type] = o

        writer.writerow(
            [
                "CE_OI", "CE_ChgOI", "CE_Vol", "CE_IV", "CE_LTP", "CE_Chg",
                "STRIKE",
                "PE_Chg", "PE_LTP", "PE_IV", "PE_Vol", "PE_ChgOI", "PE_OI",
            ]
        )
        for strike in sorted(strikes):
            ce = strikes[strike].get("CE")
            pe = strikes[strike].get("PE")
            writer.writerow(
                [
                    _num(ce.open_interest) if ce else "",
                    _num(ce.change_in_oi) if ce else "",
                    _num(ce.total_traded_volume) if ce else "",
                    _num(ce.implied_volatility) if ce else "",
                    _num(ce.last_price) if ce else "",
                    _num(ce.change) if ce else "",
                    _num(strike),
                    _num(pe.change) if pe else "",
                    _num(pe.last_price) if pe else "",
                    _num(pe.implied_volatility) if pe else "",
                    _num(pe.total_traded_volume) if pe else "",
                    _num(pe.change_in_oi) if pe else "",
                    _num(pe.open_interest) if pe else "",
                ]
            )

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f'inline; filename="{symbol.upper()}_option_chain.csv"'
            ),
            # Match the ~5-min poll cadence so clients don't hammer the DB.
            "Cache-Control": "public, max-age=60",
        },
    )
