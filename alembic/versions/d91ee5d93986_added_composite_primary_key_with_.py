"""Added composite primary key with timestamp

Revision ID: d91ee5d93986
Revises: 15020a5efbe4
Create Date: 2025-12-03 21:37:52.983572

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd91ee5d93986'
down_revision: Union[str, Sequence[str], None] = '15020a5efbe4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
