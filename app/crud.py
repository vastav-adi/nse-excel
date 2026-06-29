"""Read-side database queries used by the API."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import OptionChainSnapshot, OptionData


def list_snapshots(
    db: Session, symbol: str | None = None, limit: int = 50, offset: int = 0
) -> list[OptionChainSnapshot]:
    stmt = select(OptionChainSnapshot).order_by(
        OptionChainSnapshot.fetched_at.desc()
    )
    if symbol:
        stmt = stmt.where(OptionChainSnapshot.symbol == symbol.upper())
    stmt = stmt.limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


def get_snapshot(db: Session, snapshot_id: int) -> OptionChainSnapshot | None:
    stmt = (
        select(OptionChainSnapshot)
        .where(OptionChainSnapshot.id == snapshot_id)
        .options(selectinload(OptionChainSnapshot.options))
    )
    return db.scalars(stmt).first()


def get_latest_snapshot(db: Session, symbol: str) -> OptionChainSnapshot | None:
    stmt = (
        select(OptionChainSnapshot)
        .where(OptionChainSnapshot.symbol == symbol.upper())
        .order_by(OptionChainSnapshot.fetched_at.desc())
        .options(selectinload(OptionChainSnapshot.options))
        .limit(1)
    )
    return db.scalars(stmt).first()


def get_snapshot_options(
    db: Session,
    snapshot_id: int,
    expiry: str | None = None,
    option_type: str | None = None,
) -> list[OptionData]:
    stmt = (
        select(OptionData)
        .where(OptionData.snapshot_id == snapshot_id)
        .order_by(OptionData.strike_price.asc())
    )
    if expiry:
        stmt = stmt.where(OptionData.expiry_date == expiry)
    if option_type:
        stmt = stmt.where(OptionData.option_type == option_type.upper())
    return list(db.scalars(stmt).all())


def list_symbol_status(db: Session) -> list[dict]:
    """Per-symbol latest snapshot summary."""
    counts = dict(
        db.execute(
            select(OptionChainSnapshot.symbol, func.count(OptionChainSnapshot.id))
            .group_by(OptionChainSnapshot.symbol)
        ).all()
    )

    # Latest snapshot per symbol via a correlated max(fetched_at).
    latest_times = (
        select(
            OptionChainSnapshot.symbol,
            func.max(OptionChainSnapshot.fetched_at).label("max_fetched"),
        )
        .group_by(OptionChainSnapshot.symbol)
        .subquery()
    )
    stmt = select(OptionChainSnapshot).join(
        latest_times,
        (OptionChainSnapshot.symbol == latest_times.c.symbol)
        & (OptionChainSnapshot.fetched_at == latest_times.c.max_fetched),
    )
    out = []
    for snap in db.scalars(stmt).all():
        out.append(
            {
                "symbol": snap.symbol,
                "latest_snapshot_id": snap.id,
                "underlying_value": snap.underlying_value,
                "last_fetched_at": snap.fetched_at,
                "snapshot_count": counts.get(snap.symbol, 0),
            }
        )
    return out
