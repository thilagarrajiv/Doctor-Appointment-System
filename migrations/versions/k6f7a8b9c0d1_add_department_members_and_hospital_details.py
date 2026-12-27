"""Add department members and hospital details

Revision ID: k6f7a8b9c0d1
Revises: j5e6f7a8b9c0
"""
from alembic import op
import sqlalchemy as sa


revision = "k6f7a8b9c0d1"
down_revision = "j5e6f7a8b9c0"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("departments") as batch_op:
        batch_op.add_column(
            sa.Column(
                "hospital_details",
                sa.String(length=500),
                nullable=False,
                server_default="",
            )
        )

    with op.batch_alter_table("doctors") as batch_op:
        batch_op.add_column(sa.Column("department_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_doctors_department_id_departments",
            "departments",
            ["department_id"],
            ["id"],
        )

    op.execute(
        sa.text(
            "UPDATE departments SET hospital_details = "
            "CASE department_id "
            "WHEN 'DEPT-1001' THEN 'CarePoint Hospital - Cardiology Wing' "
            "WHEN 'DEPT-1002' THEN 'CarePoint Hospital - Neurology Wing' "
            "WHEN 'DEPT-1003' THEN 'CarePoint Hospital - Orthopedics Wing' "
            "ELSE 'CarePoint Hospital' END"
        )
    )
    op.execute(
        sa.text(
            "UPDATE doctors SET department_id = ("
            "SELECT departments.id FROM departments "
            "WHERE lower(departments.name) = lower(doctors.category)"
            ") "
            "WHERE EXISTS ("
            "SELECT 1 FROM departments "
            "WHERE lower(departments.name) = lower(doctors.category)"
            ")"
        )
    )


def downgrade():
    with op.batch_alter_table("doctors") as batch_op:
        batch_op.drop_constraint(
            "fk_doctors_department_id_departments",
            type_="foreignkey",
        )
        batch_op.drop_column("department_id")

    with op.batch_alter_table("departments") as batch_op:
        batch_op.drop_column("hospital_details")
