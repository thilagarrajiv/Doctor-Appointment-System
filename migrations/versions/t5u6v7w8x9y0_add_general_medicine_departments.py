"""Add General Medicine and Gynaecology departments

Revision ID: t5u6v7w8x9y0
Revises: f849776425b1
"""
from alembic import op
import sqlalchemy as sa
import re


revision = "t5u6v7w8x9y0"
down_revision = "f849776425b1"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    departments = sa.table(
        "departments",
        sa.column("department_id", sa.String()),
        sa.column("name", sa.String()),
        sa.column("is_active", sa.Boolean()),
        sa.column("description", sa.String()),
    )

    existing = connection.execute(
        sa.select(departments.c.department_id, departments.c.name)
    ).all()
    existing_names = {name.casefold() for _, name in existing}
    highest_id = 1000
    for department_id, _ in existing:
        match = re.fullmatch(r"DEPT-(\d+)", department_id or "")
        if match:
            highest_id = max(highest_id, int(match.group(1)))

    for name in ("General Medicine", "Gynaecology"):
        if name.casefold() in existing_names:
            continue
        highest_id += 1
        connection.execute(
            departments.insert().values(
                department_id=f"DEPT-{highest_id}",
                name=name,
                is_active=True,
                description="",
            )
        )


def downgrade():
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "DELETE FROM departments "
            "WHERE name IN ('General Medicine', 'Gynaecology') "
            "AND NOT EXISTS (SELECT 1 FROM specializations "
            "WHERE specializations.department_id = departments.id) "
            "AND NOT EXISTS (SELECT 1 FROM doctors "
            "WHERE doctors.department_id = departments.id)"
        )
    )
