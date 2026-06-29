"""ORM models for option chain snapshots and per-strike option quotes."""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class OptionChainSnapshot(Base):
    """One poll of NSE for a single symbol at a point in time."""

    __tablename__ = "option_chain_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    underlying_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    # NSE's own "as of" timestamp for the data, parsed from the payload.
    source_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    options: Mapped[list["OptionData"]] = relationship(
        back_populates="snapshot",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        Index("ix_snapshot_symbol_fetched_at", "symbol", "fetched_at"),
    )


class OptionData(Base):
    """A single CE or PE quote for one strike within a snapshot."""

    __tablename__ = "option_data"

    # BIGINT on Postgres; SQLite only autoincrements INTEGER PRIMARY KEY,
    # so fall back to INTEGER there (used by the test suite).
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("option_chain_snapshots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    expiry_date: Mapped[str] = mapped_column(String(16), nullable=False)
    strike_price: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    option_type: Mapped[str] = mapped_column(String(2), nullable=False)  # CE / PE

    open_interest: Mapped[float | None] = mapped_column(Float)
    change_in_oi: Mapped[float | None] = mapped_column(Float)
    total_traded_volume: Mapped[float | None] = mapped_column(Float)
    implied_volatility: Mapped[float | None] = mapped_column(Float)
    last_price: Mapped[float | None] = mapped_column(Float)
    change: Mapped[float | None] = mapped_column(Float)
    bid_qty: Mapped[float | None] = mapped_column(Float)
    bid_price: Mapped[float | None] = mapped_column(Float)
    ask_qty: Mapped[float | None] = mapped_column(Float)
    ask_price: Mapped[float | None] = mapped_column(Float)

    snapshot: Mapped["OptionChainSnapshot"] = relationship(back_populates="options")

    __table_args__ = (
        UniqueConstraint(
            "snapshot_id",
            "expiry_date",
            "strike_price",
            "option_type",
            name="uq_option_per_snapshot",
        ),
        Index("ix_option_strike_type", "strike_price", "option_type"),
    )
