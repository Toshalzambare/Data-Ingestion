"""Add source_type to pending_updates table

Revision ID: add_source_type_002
Revises: add_onedrive_delta_token
Create Date: 2024-01-15 10:30:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_source_type_002'
down_revision = 'add_delta_token_001'
branch_labels = None
depends_on = None


def upgrade():
    # Add source_type column to pending_updates table with default value
    op.add_column('pending_updates', 
                  sa.Column('source_type', sa.String(), 
                           nullable=False, 
                           server_default='google_drive'))


def downgrade():
    # Remove source_type column from pending_updates table
    op.drop_column('pending_updates', 'source_type')