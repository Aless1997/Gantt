"""Fase 2: CPM, vincoli estesi, pianificazione a ritroso, tempo trascorso, baseline

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_CONSTRAINTS = "constraint_type IN ('ASAP', 'SNET')"
NEW_CONSTRAINTS = "constraint_type IN ('ASAP', 'ALAP', 'SNET', 'SNLT', 'FNET', 'FNLT', 'MSO', 'MFO')"


def upgrade() -> None:
    op.create_table(
        "baseline",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("project_start", sa.DateTime(), nullable=True),
        sa.Column("project_finish", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.CheckConstraint("number BETWEEN 0 AND 10", name=op.f("ck_baseline_number_range")),
        sa.ForeignKeyConstraint(["project_id"], ["project.id"], name=op.f("fk_baseline_project_id_project"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_baseline")),
        sa.UniqueConstraint("project_id", "number", name="uq_baseline_project_number"),
    )
    op.create_index(op.f("ix_baseline_project_id"), "baseline", ["project_id"])
    op.create_table(
        "baseline_task",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("baseline_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("start", sa.DateTime(), nullable=False),
        sa.Column("finish", sa.DateTime(), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("percent_complete", sa.Float(), nullable=False),
        sa.Column("is_milestone", sa.Boolean(), nullable=False),
        sa.Column("work_hours", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["baseline_id"], ["baseline.id"], name=op.f("fk_baseline_task_baseline_id_baseline"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["task.id"], name=op.f("fk_baseline_task_task_id_task"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_baseline_task")),
        sa.UniqueConstraint("baseline_id", "task_id", name="uq_baseline_task_pair"),
    )
    op.create_index(op.f("ix_baseline_task_baseline_id"), "baseline_task", ["baseline_id"])
    op.create_index(op.f("ix_baseline_task_task_id"), "baseline_task", ["task_id"])

    with op.batch_alter_table("project", recreate="always") as b:
        b.add_column(sa.Column("schedule_from", sa.String(length=10), server_default="start", nullable=False))
        b.create_check_constraint(op.f("ck_project_schedule_from_valid"), "schedule_from IN ('start', 'finish')")

    with op.batch_alter_table("task", recreate="always") as b:
        b.add_column(sa.Column("duration_elapsed", sa.Boolean(), server_default="0", nullable=False))
        b.add_column(sa.Column("early_start", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("early_finish", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("late_start", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("late_finish", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("total_float", sa.Integer(), nullable=True))
        b.add_column(sa.Column("is_critical", sa.Boolean(), server_default="0", nullable=False))
        b.drop_constraint(op.f("ck_task_constraint_valid"), type_="check")
        b.create_check_constraint(op.f("ck_task_constraint_valid"), NEW_CONSTRAINTS)

    with op.batch_alter_table("task_dependency") as b:
        b.add_column(sa.Column("lag_elapsed", sa.Boolean(), server_default="0", nullable=False))


def downgrade() -> None:
    # I vincoli non supportati dalla revisione 0001 tornano ad «ASAP».
    op.execute("UPDATE task SET constraint_type='ASAP', constraint_date=NULL WHERE constraint_type NOT IN ('ASAP','SNET')")
    with op.batch_alter_table("task_dependency") as b:
        b.drop_column("lag_elapsed")
    with op.batch_alter_table("task", recreate="always") as b:
        b.drop_constraint(op.f("ck_task_constraint_valid"), type_="check")
        b.create_check_constraint(op.f("ck_task_constraint_valid"), OLD_CONSTRAINTS)
        for c in ("is_critical", "total_float", "late_finish", "late_start", "early_finish", "early_start", "duration_elapsed"):
            b.drop_column(c)
    with op.batch_alter_table("project", recreate="always") as b:
        b.drop_constraint(op.f("ck_project_schedule_from_valid"), type_="check")
        b.drop_column("schedule_from")
    op.drop_table("baseline_task")
    op.drop_table("baseline")
