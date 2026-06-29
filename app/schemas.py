"""Pydantic response/request schemas."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class OptionDataOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    expiry_date: str
    strike_price: float
    option_type: str
    open_interest: float | None = None
    change_in_oi: float | None = None
    total_traded_volume: float | None = None
    implied_volatility: float | None = None
    last_price: float | None = None
    change: float | None = None
    bid_qty: float | None = None
    bid_price: float | None = None
    ask_qty: float | None = None
    ask_price: float | None = None


class SnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    underlying_value: float | None = None
    source_timestamp: datetime | None = None
    fetched_at: datetime


class SnapshotDetailOut(SnapshotOut):
    options: list[OptionDataOut] = []


class SymbolStatusOut(BaseModel):
    symbol: str
    latest_snapshot_id: int | None = None
    underlying_value: float | None = None
    last_fetched_at: datetime | None = None
    snapshot_count: int = 0


class FetchResult(BaseModel):
    symbol: str
    snapshot_id: int
    rows: int
    underlying_value: float | None = None
    fetched_at: datetime
