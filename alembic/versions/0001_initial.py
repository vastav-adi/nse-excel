"""initial option chain schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-06-28

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "option_chain_snapshots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("underlying_value", sa.Float(), nullable=True),
        sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_option_chain_snapshots_symbol"),
        "option_chain_snapshots",
        ["symbol"],
    )
    op.create_index(
        "ix_snapshot_symbol_fetched_at",
        "option_chain_snapshots",
        ["symbol", "fetched_at"],
    )

    op.create_table(
        "option_data",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("snapshot_id", sa.Integer(), nullable=False),
        sa.Column("expiry_date", sa.String(length=16), nullable=False),
        sa.Column("strike_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("option_type", sa.String(length=2), nullable=False),
        sa.Column("open_interest", sa.Float(), nullable=True),
        sa.Column("change_in_oi", sa.Float(), nullable=True),
        sa.Column("total_traded_volume", sa.Float(), nullable=True),
        sa.Column("implied_volatility", sa.Float(), nullable=True),
        sa.Column("last_price", sa.Float(), nullable=True),
        sa.Column("change", sa.Float(), nullable=True),
        sa.Column("bid_qty", sa.Float(), nullable=True),
        sa.Column("bid_price", sa.Float(), nullable=True),
        sa.Column("ask_qty", sa.Float(), nullable=True),
        sa.Column("ask_price", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            ["option_chain_snapshots.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "snapshot_id",
            "expiry_date",
            "strike_price",
            "option_type",
            name="uq_option_per_snapshot",
        ),
    )
    op.create_index(
        op.f("ix_option_data_snapshot_id"), "option_data", ["snapshot_id"]
    )
    op.create_index(
        "ix_option_strike_type", "option_data", ["strike_price", "option_type"]
    )


def downgrade() -> None:
    op.drop_index("ix_option_strike_type", table_name="option_data")
    op.drop_index(op.f("ix_option_data_snapshot_id"), table_name="option_data")
    op.drop_table("option_data")
    op.drop_index(
        "ix_snapshot_symbol_fetched_at", table_name="option_chain_snapshots"
    )
    op.drop_index(
        op.f("ix_option_chain_snapshots_symbol"),
        table_name="option_chain_snapshots",
    )
    op.drop_table("option_chain_snapshots")
