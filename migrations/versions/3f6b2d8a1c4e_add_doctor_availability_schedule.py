"""Add doctor availability schedule

Revision ID: 3f6b2d8a1c4e
Revises: e58ed6835f50
"""
from alembic import op
import sqlalchemy as sa


revision = "3f6b2d8a1c4e"
down_revision = "e58ed6835f50"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("details") as batch_op:
        batch_op.alter_column("age", existing_type=sa.Integer(), nullable=True)

    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("availability_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("availability_time", sa.Time(), nullable=True))


def downgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.drop_column("availability_time")
        batch_op.drop_column("availability_date")

    with op.batch_alter_table("details") as batch_op:
        batch_op.alter_column("age", existing_type=sa.Integer(), nullable=False)
