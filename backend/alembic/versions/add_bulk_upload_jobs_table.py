"""add_bulk_upload_jobs_table

Revision ID: add_bulk_upload_jobs_table
Revises: baseline_dev_schema_2025_12
Create Date: 2025-12-24 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = 'add_bulk_upload_jobs_table'
down_revision: Union[str, Sequence[str], None] = 'baseline_dev_schema_2025_12'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add bulk_upload_jobs table for storing bulk upload job status."""
    op.create_table(
        'bulk_upload_jobs',
        sa.Column('job_id', sa.String(length=36), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='pending'),
        sa.Column('progress', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('result', mysql.LONGTEXT(), nullable=True),
        sa.Column('error', mysql.LONGTEXT(), nullable=True),
        sa.Column('filename', sa.String(length=255), nullable=True),
        sa.Column('language', sa.String(length=10), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), onupdate=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('job_id')
    )
    op.create_index('idx_bulk_upload_jobs_status', 'bulk_upload_jobs', ['status'], unique=False)
    op.create_index('idx_bulk_upload_jobs_created', 'bulk_upload_jobs', ['created_at'], unique=False)


def downgrade() -> None:
    """Remove bulk_upload_jobs table."""
    op.drop_index('idx_bulk_upload_jobs_created', table_name='bulk_upload_jobs')
    op.drop_index('idx_bulk_upload_jobs_status', table_name='bulk_upload_jobs')
    op.drop_table('bulk_upload_jobs')
