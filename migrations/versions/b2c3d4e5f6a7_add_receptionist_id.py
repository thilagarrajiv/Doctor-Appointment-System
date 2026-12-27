"""Add receptionist ID

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
"""
from alembic import op
import sqlalchemy as sa


revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("receptionists") as batch_op:
        batch_op.add_column(sa.Column("receptionist_id", sa.String(length=50), nullable=True))
        batch_op.create_unique_constraint("uq_receptionists_receptionist_id", ["receptionist_id"])


def downgrade():
    with op.batch_alter_table("receptionists") as batch_op:
        batch_op.drop_constraint("uq_receptionists_receptionist_id", type_="unique")
        batch_op.drop_column("receptionist_id")
