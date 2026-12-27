"""Create hospital settings

Revision ID: m8b9c0d1e2f3
Revises: l7a8b9c0d1e2
"""
from alembic import op
import sqlalchemy as sa
from datetime import time


revision = "m8b9c0d1e2f3"
down_revision = "l7a8b9c0d1e2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "hospital_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("hospital_name", sa.String(length=100), nullable=False),
        sa.Column("hospital_address", sa.String(length=255), nullable=False),
        sa.Column("working_hours_from", sa.Time(), nullable=False),
        sa.Column("working_hours_to", sa.Time(), nullable=False),
        sa.Column("working_days", sa.String(length=255), nullable=False),
        sa.Column("appointment_duration", sa.Integer(), nullable=False),
        sa.Column("appointment_booking_enabled", sa.Boolean(), nullable=False),
        sa.Column("contact_phone", sa.String(length=15), nullable=False),
        sa.Column("contact_email", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.bulk_insert(
        sa.table(
            "hospital_settings",
            sa.column("hospital_name", sa.String()),
            sa.column("hospital_address", sa.String()),
            sa.column("working_hours_from", sa.Time()),
            sa.column("working_hours_to", sa.Time()),
            sa.column("working_days", sa.String()),
            sa.column("appointment_duration", sa.Integer()),
            sa.column("appointment_booking_enabled", sa.Boolean()),
            sa.column("contact_phone", sa.String()),
            sa.column("contact_email", sa.String()),
        ),
        [
            {
                "hospital_name": "CarePoint Hospital",
                "hospital_address": "Hospital address",
                "working_hours_from": time(8, 0),
                "working_hours_to": time(18, 0),
                "working_days": "Monday,Tuesday,Wednesday,Thursday,Friday",
                "appointment_duration": 30,
                "appointment_booking_enabled": True,
                "contact_phone": "0000000000",
                "contact_email": "contact@carepoint.example",
            }
        ],
    )


def downgrade():
    op.drop_table("hospital_settings")
