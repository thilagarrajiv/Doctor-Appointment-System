"""Add patient ID

Revision ID: a1b2c3d4e5f6
Revises: c7d1e4f9a2b6
"""
from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e5f6"
down_revision = "c7d1e4f9a2b6"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("patients") as batch_op:
        batch_op.add_column(sa.Column("patient_id", sa.String(length=50), nullable=True))
        batch_op.create_unique_constraint("uq_patients_patient_id", ["patient_id"])


def downgrade():
    with op.batch_alter_table("patients") as batch_op:
        batch_op.drop_constraint("uq_patients_patient_id", type_="unique")
        batch_op.drop_column("patient_id")
