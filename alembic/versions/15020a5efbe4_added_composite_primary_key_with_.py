"""Added composite primary key with timestamp

Revision ID: 15020a5efbe4
Revises: 3bc8ceae6e1c
Create Date: 2025-12-03 21:08:04.838294

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '15020a5efbe4'
down_revision: Union[str, Sequence[str], None] = '3bc8ceae6e1c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
