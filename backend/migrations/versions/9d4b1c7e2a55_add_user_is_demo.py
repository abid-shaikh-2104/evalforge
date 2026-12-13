"""add_user_is_demo

Revision ID: 9d4b1c7e2a55
Revises: 7c1f9a2b3d40
Create Date: 2026-12-13 12:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9d4b1c7e2a55"
down_revision: str | None = "7c1f9a2b3d40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "is_demo",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "is_demo")
