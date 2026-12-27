"""Replace doctor availability date with month

Revision ID: 8a3f5d9c2b71
Revises: 3f6b2d8a1c4e
"""
from alembic import op
import sqlalchemy as sa


revision = "8a3f5d9c2b71"
down_revision = "3f6b2d8a1c4e"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("availability_month", sa.String(length=7), nullable=True))
        batch_op.drop_column("availability_date")


def downgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("availability_date", sa.Date(), nullable=True))
        batch_op.drop_column("availability_month")
