"""add doctor leave dates

Revision ID: h1i2j3k4l5m6
Revises: g2b3c4d5e6f7
Create Date: 2026-12-17
"""

from alembic import op
import sqlalchemy as sa


revision = "h1i2j3k4l5m6"
down_revision = "p2q3r4s5t6u7"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("leave_dates", sa.String(length=2000), nullable=True))


def downgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.drop_column("leave_dates")
