"""create consultations

Revision ID: q2r3s4t5u6v7
Revises: h1i2j3k4l5m6
Create Date: 2026-12-17
"""

from alembic import op
import sqlalchemy as sa


revision = "q2r3s4t5u6v7"
down_revision = "h1i2j3k4l5m6"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "consultations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("doctor_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=True),
        sa.Column("symptoms", sa.Text(), nullable=False),
        sa.Column("diagnosis", sa.Text(), nullable=False),
        sa.Column("treatment_notes", sa.Text(), nullable=False),
        sa.Column("follow_up_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["appointment_id"], ["appointments.id"]),
        sa.ForeignKeyConstraint(["doctor_id"], ["doctors.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("consultations") as batch_op:
        batch_op.create_index(
            batch_op.f("ix_consultations_appointment_id"),
            ["appointment_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_consultations_doctor_id"),
            ["doctor_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_consultations_patient_id"),
            ["patient_id"],
            unique=False,
        )


def downgrade():
    with op.batch_alter_table("consultations") as batch_op:
        batch_op.drop_index(batch_op.f("ix_consultations_appointment_id"))
        batch_op.drop_index(batch_op.f("ix_consultations_doctor_id"))
        batch_op.drop_index(batch_op.f("ix_consultations_patient_id"))
    op.drop_table("consultations")
