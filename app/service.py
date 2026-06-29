"""Business logic: fetch from NSE, parse, and persist snapshots."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models import OptionChainSnapshot, OptionData
from app.nse_client import NSEClient, NSEError
from app.schemas import FetchResult

logger = logging.getLogger(__name__)

# NSE timestamps look like "28-Jun-2026 15:30:00".
_NSE_TS_FORMAT = "%d-%b-%Y %H:%M:%S"


def _parse_timestamp(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.strptime(raw.strip(), _NSE_TS_FORMAT).replace(
            tzinfo=timezone.utc
        )
    except (ValueError, TypeError):
        logger.warning("could not parse NSE timestamp: %r", raw)
        return None


def _leg_to_row(snapshot_id: int, expiry: str, strike: float, otype: str, leg: dict):
    """Map one CE/PE leg dict from NSE into an OptionData row."""
    return OptionData(
        snapshot_id=snapshot_id,
        expiry_date=expiry,
        strike_price=strike,
        option_type=otype,
        open_interest=leg.get("openInterest"),
        change_in_oi=leg.get("changeinOpenInterest"),
        total_traded_volume=leg.get("totalTradedVolume"),
        implied_volatility=leg.get("impliedVolatility"),
        last_price=leg.get("lastPrice"),
        change=leg.get("change"),
        # NSE renamed the depth fields in the v3 API; accept both schemes.
        bid_qty=leg.get("bidQty", leg.get("buyQuantity1")),
        bid_price=leg.get("bidprice", leg.get("buyPrice1")),
        ask_qty=leg.get("askQty", leg.get("sellQuantity1")),
        ask_price=leg.get("askPrice", leg.get("sellPrice1")),
    )


def persist_snapshot(db: Session, symbol: str, raw: dict) -> FetchResult:
    """Parse a raw NSE payload and store it as a new snapshot."""
    records = raw.get("records", {})
    rows = records.get("data", []) or []

    underlying = None
    for entry in rows:
        leg = entry.get("CE") or entry.get("PE")
        if leg and leg.get("underlyingValue"):
            underlying = leg["underlyingValue"]
            break

    snapshot = OptionChainSnapshot(
        symbol=symbol.upper(),
        underlying_value=underlying,
        source_timestamp=_parse_timestamp(records.get("timestamp")),
    )
    db.add(snapshot)
    db.flush()  # assign snapshot.id

    option_rows: list[OptionData] = []
    for entry in rows:
        # v3 rows carry "expiryDates"; the legacy format used "expiryDate".
        expiry = entry.get("expiryDate") or entry.get("expiryDates") or ""
        strike = entry.get("strikePrice")
        if strike is None:
            continue
        if ce := entry.get("CE"):
            option_rows.append(_leg_to_row(snapshot.id, expiry, strike, "CE", ce))
        if pe := entry.get("PE"):
            option_rows.append(_leg_to_row(snapshot.id, expiry, strike, "PE", pe))

    db.add_all(option_rows)
    db.commit()
    db.refresh(snapshot)

    logger.info(
        "stored snapshot %s for %s (%d rows, underlying=%s)",
        snapshot.id,
        symbol,
        len(option_rows),
        underlying,
    )
    return FetchResult(
        symbol=snapshot.symbol,
        snapshot_id=snapshot.id,
        rows=len(option_rows),
        underlying_value=underlying,
        fetched_at=snapshot.fetched_at,
    )


def fetch_and_store(db: Session, symbol: str, client: NSEClient | None = None) -> FetchResult:
    """Fetch one symbol from NSE and persist it. Raises NSEError on failure."""
    own_client = client is None
    client = client or NSEClient()
    try:
        raw = client.fetch_raw(symbol)
        return persist_snapshot(db, symbol, raw)
    finally:
        if own_client:
            client.close()


def fetch_all_symbols(db_factory) -> list[FetchResult]:
    """Fetch every configured symbol, reusing one primed NSE session.

    ``db_factory`` is a callable returning a new Session (e.g. SessionLocal),
    so each symbol gets a fresh transaction and one failure won't roll back
    the others.
    """
    results: list[FetchResult] = []
    with NSEClient() as client:
        for symbol in settings.symbols:
            db = db_factory()
            try:
                results.append(fetch_and_store(db, symbol, client=client))
            except NSEError as exc:
                logger.error("fetch failed for %s: %s", symbol, exc)
                db.rollback()
            except Exception:  # noqa: BLE001 - keep the loop alive
                logger.exception("unexpected error storing %s", symbol)
                db.rollback()
            finally:
                db.close()
    return results
