"""merge_heads

Revision ID: 98ec42522f48
Revises: add_hybrid_auth, add_source_type_002
Create Date: 2025-09-05 21:18:44.843921

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '98ec42522f48'
down_revision: Union[str, Sequence[str], None] = ('add_hybrid_auth', 'add_source_type_002')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
