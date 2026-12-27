"""Add department description

Revision ID: j5e6f7a8b9c0
Revises: i4d5e6f7a8b9
"""
from alembic import op
import sqlalchemy as sa


revision = "j5e6f7a8b9c0"
down_revision = "i4d5e6f7a8b9"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("departments") as batch_op:
        batch_op.add_column(
            sa.Column(
                "description",
                sa.String(length=500),
                nullable=False,
                server_default="",
            )
        )
    op.execute(
        sa.text(
            "UPDATE departments SET description = "
            "CASE department_id "
            "WHEN 'DEPT-1001' THEN 'Diagnosis and treatment of heart conditions.' "
            "WHEN 'DEPT-1002' THEN 'Diagnosis and treatment of nervous system conditions.' "
            "WHEN 'DEPT-1003' THEN 'Diagnosis and treatment of bone and joint conditions.' "
            "ELSE description END"
        )
    )


def downgrade():
    with op.batch_alter_table("departments") as batch_op:
        batch_op.drop_column("description")
