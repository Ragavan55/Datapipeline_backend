"""add parent_data column to data_rows

Revision ID: add_parent_data_001
Revises: bcdddf3f84a0
Create Date: 2026-03-05 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'add_parent_data_001'
down_revision = 'bcdddf3f84a0'
branch_labels = None
depends_on = None


def upgrade():
    # Add parent_data column to data_rows table
    op.add_column('data_rows', sa.Column('parent_data', sa.JSON(), nullable=True))
    
    # Copy existing data to parent_data (initial migration)
    op.execute("""
        UPDATE data_rows 
        SET parent_data = data 
        WHERE parent_data IS NULL
    """)


def downgrade():
    # Remove parent_data column
    op.drop_column('data_rows', 'parent_data')
