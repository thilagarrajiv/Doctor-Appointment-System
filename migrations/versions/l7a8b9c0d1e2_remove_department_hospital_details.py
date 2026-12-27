"""Remove department hospital details

Revision ID: l7a8b9c0d1e2
Revises: k6f7a8b9c0d1
"""
from alembic import op
import sqlalchemy as sa


revision = "l7a8b9c0d1e2"
down_revision = "k6f7a8b9c0d1"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("departments") as batch_op:
        batch_op.drop_column("hospital_details")


def downgrade():
    with op.batch_alter_table("departments") as batch_op:
        batch_op.add_column(
            sa.Column(
                "hospital_details",
                sa.String(length=500),
                nullable=False,
                server_default="",
            )
        )
