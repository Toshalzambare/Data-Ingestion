"""Add source_type to synced_files

Revision ID: add_source_type_001
Revises: add_hybrid_auth_and_connectors
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_source_type_001'
down_revision = '064c83208c9e'
branch_labels = None
depends_on = None


def upgrade():
    # Add source_type column to synced_files table
    op.add_column('synced_files', 
        sa.Column('source_type', sa.String(), nullable=True, server_default='google_drive')
    )
    
    # Update existing records to have 'google_drive' as source_type
    op.execute("UPDATE synced_files SET source_type = 'google_drive' WHERE source_type IS NULL")
    
    # Create index for better query performance
    op.create_index('ix_synced_files_source_type', 'synced_files', ['source_type'])


def downgrade():
    # Remove the index
    op.drop_index('ix_synced_files_source_type', table_name='synced_files')
    
    # Remove the column
    op.drop_column('synced_files', 'source_type')