# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""add catalog source_comment

Revision ID: 9f3c2a7d4e61
Revises: d81f3c6a2b47
Create Date: 2026-12-30 16:50:00.000000

"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9f3c2a7d4e61"
down_revision: str | Sequence[str] | None = "d81f3c6a2b47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "catalog_table", sa.Column("source_comment", sa.Text(), nullable=True)
    )
    op.add_column(
        "catalog_column", sa.Column("source_comment", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("catalog_column", "source_comment")
    op.drop_column("catalog_table", "source_comment")
