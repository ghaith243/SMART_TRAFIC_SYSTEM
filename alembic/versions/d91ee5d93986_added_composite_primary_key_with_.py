"""Added composite primary key with timestamp + Timescale hypertable

Revision ID: d91ee5d93986
Revises: 15020a5efbe4
Create Date: 2025-12-03 21:37:52.983572
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d91ee5d93986"
down_revision: Union[str, Sequence[str], None] = "15020a5efbe4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Upgrade schema:
    - Ensure timescaledb extension exists
    - Convert traffic_metrics to a hypertable (if table exists)
    """

    # 1) Activer l'extension TimescaleDB
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb;")

    # 2) Convertir traffic_metrics en hypertable (si la table existe)
    op.execute(
        """
        DO $$
        BEGIN
            IF to_regclass('public.traffic_metrics') IS NOT NULL THEN
                PERFORM create_hypertable(
                    'traffic_metrics',
                    'timestamp',
                    if_not_exists => TRUE
                );
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """
    Downgrade schema:
    TimescaleDB ne fournit pas un "undo" simple et sûr pour revenir d'une hypertable
    vers une table normale sans opérations lourdes.

    On laisse donc ce downgrade en no-op.
    """
    pass
