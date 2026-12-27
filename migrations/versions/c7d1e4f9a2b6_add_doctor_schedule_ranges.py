"""Add doctor schedule ranges

Revision ID: c7d1e4f9a2b6
Revises: 8a3f5d9c2b71
"""
from alembic import op
import sqlalchemy as sa


revision = "c7d1e4f9a2b6"
down_revision = "8a3f5d9c2b71"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("availability_month_from", sa.String(length=7), nullable=True))
        batch_op.add_column(sa.Column("availability_month_to", sa.String(length=7), nullable=True))
        batch_op.add_column(sa.Column("availability_time_from", sa.Time(), nullable=True))
        batch_op.add_column(sa.Column("availability_time_to", sa.Time(), nullable=True))

    op.execute(
        """
        UPDATE doctors
        SET availability_month_from = availability_month,
            availability_time_from = availability_time
        """
    )

    with op.batch_alter_table("doctors") as batch_op:
        batch_op.drop_column("availability_month")
        batch_op.drop_column("availability_time")


def downgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("availability_month", sa.String(length=7), nullable=True))
        batch_op.add_column(sa.Column("availability_time", sa.Time(), nullable=True))
        batch_op.drop_column("availability_time_to")
        batch_op.drop_column("availability_time_from")
        batch_op.drop_column("availability_month_to")
        batch_op.drop_column("availability_month_from")
