"""Unit tests for the NSE payload parsing / persistence layer."""
from datetime import datetime, timezone

from app.models import OptionChainSnapshot, OptionData
from app.service import _parse_timestamp, persist_snapshot
from tests.sample_nse import SAMPLE_PAYLOAD


def test_parse_timestamp_valid():
    ts = _parse_timestamp("28-Jun-2026 15:30:00")
    assert ts == datetime(2026, 6, 28, 15, 30, tzinfo=timezone.utc)


def test_parse_timestamp_invalid_returns_none():
    assert _parse_timestamp("not a date") is None
    assert _parse_timestamp(None) is None


def test_persist_snapshot_stores_all_legs(db):
    result = persist_snapshot(db, "NIFTY", SAMPLE_PAYLOAD)

    # 2 legs on the first strike + 1 CE-only leg on the second = 3 rows.
    assert result.rows == 3
    assert result.symbol == "NIFTY"
    assert result.underlying_value == 18250.75

    snap = db.get(OptionChainSnapshot, result.snapshot_id)
    assert snap is not None
    assert snap.underlying_value == 18250.75
    # SQLite stores naive datetimes; compare wall-clock (tz parsing is
    # covered separately by test_parse_timestamp_valid).
    assert snap.source_timestamp.replace(tzinfo=None) == datetime(
        2026, 6, 28, 15, 30
    )
    assert len(snap.options) == 3


def test_persist_snapshot_maps_ce_fields(db):
    result = persist_snapshot(db, "NIFTY", SAMPLE_PAYLOAD)

    ce = (
        db.query(OptionData)
        .filter_by(
            snapshot_id=result.snapshot_id,
            strike_price=18000,
            option_type="CE",
        )
        .one()
    )
    assert ce.open_interest == 1200
    assert ce.change_in_oi == 150
    assert ce.last_price == 320.5
    assert ce.bid_price == 319.0  # mapped from NSE's lowercase "bidprice"
    assert ce.ask_price == 321.0


def test_persist_snapshot_handles_empty_data(db):
    result = persist_snapshot(db, "NIFTY", {"records": {"data": []}})
    assert result.rows == 0
    assert result.underlying_value is None
