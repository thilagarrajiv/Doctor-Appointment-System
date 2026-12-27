"""Seed initial departments

Revision ID: i4d5e6f7a8b9
Revises: h3c4d5e6f7a8
"""
from alembic import op
import sqlalchemy as sa


revision = "i4d5e6f7a8b9"
down_revision = "h3c4d5e6f7a8"
branch_labels = None
depends_on = None


def upgrade():
    departments = sa.table(
        "departments",
        sa.column("department_id", sa.String()),
        sa.column("name", sa.String()),
        sa.column("is_active", sa.Boolean()),
    )
    op.bulk_insert(
        departments,
        [
            {
                "department_id": "DEPT-1001",
                "name": "Cardiology",
                "is_active": True,
            },
            {
                "department_id": "DEPT-1002",
                "name": "Neurology",
                "is_active": True,
            },
            {
                "department_id": "DEPT-1003",
                "name": "Orthopedics",
                "is_active": True,
            },
        ],
    )


def downgrade():
    op.execute(
        sa.text(
            "DELETE FROM departments "
            "WHERE department_id IN ('DEPT-1001', 'DEPT-1002', 'DEPT-1003')"
        )
    )
