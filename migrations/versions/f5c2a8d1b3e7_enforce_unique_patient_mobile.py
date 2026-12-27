"""Enforce unique patient mobile numbers

Revision ID: f5c2a8d1b3e7
Revises: e4b7c9a1d6f3
"""
from alembic import op


revision = "f5c2a8d1b3e7"
down_revision = "e4b7c9a1d6f3"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("patients") as batch_op:
        batch_op.create_unique_constraint(
            "uq_patients_mobile_number", ["mobile_number"]
        )


def downgrade():
    with op.batch_alter_table("patients") as batch_op:
        batch_op.drop_constraint("uq_patients_mobile_number", type_="unique")
