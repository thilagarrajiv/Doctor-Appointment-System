"""Add appointment cancellation rule

Revision ID: n9c0d1e2f3a4
Revises: m8b9c0d1e2f3
"""
from alembic import op
import sqlalchemy as sa


revision = "n9c0d1e2f3a4"
down_revision = "m8b9c0d1e2f3"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("hospital_settings") as batch_op:
        batch_op.add_column(
            sa.Column(
                "appointment_cancellation_hours",
                sa.Integer(),
                nullable=False,
                server_default="24",
            )
        )


def downgrade():
    with op.batch_alter_table("hospital_settings") as batch_op:
        batch_op.drop_column("appointment_cancellation_hours")
