"""Add timestamp to primary key

Revision ID: 6d400255b5a8
Revises: 15876321133b
Create Date: 2025-12-03 20:02:45.227502

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6d400255b5a8'
down_revision: Union[str, Sequence[str], None] = '15876321133b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
