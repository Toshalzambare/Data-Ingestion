"""Add delta_token to Connector model

Revision ID: add_delta_token_001
Revises: add_source_type_to_synced_files
Create Date: 2025-01-04 10:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_delta_token_001'
down_revision = 'add_source_type_001'
branch_labels = None
depends_on = None


def upgrade():
    # Add delta_token column to connectors table
    op.add_column('connectors', sa.Column('delta_token', sa.String(), nullable=True))


def downgrade():
    # Remove delta_token column from connectors table
    op.drop_column('connectors', 'delta_token')