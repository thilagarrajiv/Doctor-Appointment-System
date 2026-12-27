"""Create patient appointment notifications

Revision ID: p2q3r4s5t6u7
Revises: o1p2q3r4s5t6
"""
from alembic import op
import sqlalchemy as sa


revision = "p2q3r4s5t6u7"
down_revision = "o1p2q3r4s5t6"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("patient_id", sa.Integer(), nullable=False),
        sa.Column("appointment_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["appointment_id"], ["appointments.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_notifications_appointment_id"),
        "notifications",
        ["appointment_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notifications_patient_id"),
        "notifications",
        ["patient_id"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        op.f("ix_notifications_patient_id"), table_name="notifications"
    )
    op.drop_index(
        op.f("ix_notifications_appointment_id"), table_name="notifications"
    )
    op.drop_table("notifications")
