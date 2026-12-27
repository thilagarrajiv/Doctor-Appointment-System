"""Create specializations

Revision ID: f1a2b3c4d5e6
Revises: d9e4f1a7c3b2, f5c2a8d1b3e7
"""
from alembic import op
import sqlalchemy as sa


revision = "f1a2b3c4d5e6"
down_revision = ("d9e4f1a7c3b2", "f5c2a8d1b3e7")
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "specializations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )


def downgrade():
    op.drop_table("specializations")
