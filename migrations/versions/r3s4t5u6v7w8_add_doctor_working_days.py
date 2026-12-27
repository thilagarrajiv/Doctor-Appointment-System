"""add doctor working weekdays

Revision ID: r3s4t5u6v7w8
Revises: q2r3s4t5u6v7
Create Date: 2026-12-18
"""

from alembic import op
import sqlalchemy as sa


revision = "r3s4t5u6v7w8"
down_revision = "q2r3s4t5u6v7"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("working_days", sa.String(length=100), nullable=True))


def downgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.drop_column("working_days")
