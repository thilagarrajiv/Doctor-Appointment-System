"""add appointment and rejection reasons

Revision ID: s4t5u6v7w8x9
Revises: r3s4t5u6v7w8
Create Date: 2026-12-21
"""

from alembic import op
import sqlalchemy as sa


revision = "s4t5u6v7w8x9"
down_revision = "r3s4t5u6v7w8"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("appointments") as batch_op:
        batch_op.add_column(sa.Column("reason", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("rejection_reason", sa.String(length=500), nullable=True))


def downgrade():
    with op.batch_alter_table("appointments") as batch_op:
        batch_op.drop_column("rejection_reason")
        batch_op.drop_column("reason")
