"""add active to catalog

Revision ID: b7c3e9a14f20
Revises: 5d2e8c41b7a9
Create Date: 2026-11-28 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7c3e9a14f20"
down_revision: str | Sequence[str] | None = "5d2e8c41b7a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# as listas fixas que o admin mantém
TABLES = ("categories", "locations", "colors")


def upgrade() -> None:
    # ninguém apaga uma entrada que um item ou relato usa: o admin desativa, e as que já
    # existem continuam ativas
    for table in TABLES:
        op.add_column(
            table, sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False)
        )


def downgrade() -> None:
    for table in TABLES:
        op.drop_column(table, "active")
