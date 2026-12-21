"""Añade inactividad y persistencia. Las sesiones anteriores requieren nuevo login."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("refresh_tokens", sa.Column("ultima_actividad", sa.DateTime(), nullable=True))
    op.add_column(
        "refresh_tokens",
        sa.Column("recordarme", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE refresh_tokens SET revocado=UTC_TIMESTAMP() WHERE revocado IS NULL")


def downgrade() -> None:
    op.execute("UPDATE refresh_tokens SET revocado=UTC_TIMESTAMP() WHERE revocado IS NULL")
    op.drop_column("refresh_tokens", "recordarme")
    op.drop_column("refresh_tokens", "ultima_actividad")
