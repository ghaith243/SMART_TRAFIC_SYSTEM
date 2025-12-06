"""Add timestamp to primary key as composite

Revision ID: 3bc8ceae6e1c
Revises: 6d400255b5a8
Create Date: 2025-12-03 20:05:50.668508

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3bc8ceae6e1c'
down_revision: Union[str, Sequence[str], None] = '6d400255b5a8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
