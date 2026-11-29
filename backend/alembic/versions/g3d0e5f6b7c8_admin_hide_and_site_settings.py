"""admin area part 2: hidden maps and places, and site settings

Revision ID: g3d0e5f6b7c8
Revises: f2c9d4e5a6b7
Create Date: 2026-11-29 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'g3d0e5f6b7c8'
down_revision: Union[str, Sequence[str], None] = 'f2c9d4e5a6b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("maps", sa.Column("hidden_at", sa.DateTime(), nullable=True))
    op.add_column("locations", sa.Column("hidden_at", sa.DateTime(), nullable=True))
    op.create_table(
        "site_settings",
        sa.Column("key", sa.String(length=40), nullable=False),
        sa.Column("value", sa.String(length=500), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("site_settings")
    op.drop_column("locations", "hidden_at")
    op.drop_column("maps", "hidden_at")
