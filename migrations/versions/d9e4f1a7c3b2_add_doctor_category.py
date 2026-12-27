"""Add doctor category

Revision ID: d9e4f1a7c3b2
Revises: b2c3d4e5f6a7
"""
from alembic import op
import sqlalchemy as sa


revision = "d9e4f1a7c3b2"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("category", sa.String(length=100), nullable=True))

    op.execute(
        """
        UPDATE doctors
        SET category = 'Skin Doctor'
        WHERE id IN (
            SELECT id
            FROM details
            WHERE role = 'doctor' AND lower(trim(name)) = 'adithya'
        )
        """
    )


def downgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.drop_column("category")
