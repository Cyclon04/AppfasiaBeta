"""diagnostic_completed, session analytics metadata, chat history, and notifications

Revision ID: 0004_diagnostic_chat_notifications
Revises: 0003_analytics_and_pending_context
Create Date: 2026-11-29 19:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0004_diagnostic_chat_notifications"
down_revision: Union[str, None] = "0003_analytics_and_pending_context"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "patients_state",
        sa.Column("diagnostic_completed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )

    op.add_column(
        "session_analytics_history",
        sa.Column("session_mode", sa.String(length=32), server_default="REGULAR_LESSON", nullable=False),
    )
    op.add_column(
        "session_analytics_history",
        sa.Column("duration_sec", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column(
        "session_analytics_history",
        sa.Column("termination_reason", sa.String(length=64), server_default="COMPLETED_NORMALLY", nullable=False),
    )

    op.create_table(
        "guardian_chat_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("patient_id", sa.String(length=64), nullable=False),
        sa.Column("guardian_id", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=24), server_default="gemini", nullable=False),
        sa.Column("red_flag_detected", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["guardian_id"], ["guardians.guardian_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients_state.patient_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_guardian_chat_messages_patient_id", "guardian_chat_messages", ["patient_id"])
    op.create_index("ix_guardian_chat_messages_guardian_id", "guardian_chat_messages", ["guardian_id"])

    op.create_table(
        "guardian_notifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("notification_id", sa.String(length=64), nullable=False),
        sa.Column("patient_id", sa.String(length=64), nullable=False),
        sa.Column("guardian_id", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=32), server_default="SESSION_COMPLETED", nullable=False),
        sa.Column("title", sa.String(length=140), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["guardian_id"], ["guardians.guardian_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["patient_id"], ["patients_state.patient_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_guardian_notifications_notification_id", "guardian_notifications", ["notification_id"], unique=True)
    op.create_index("ix_guardian_notifications_patient_id", "guardian_notifications", ["patient_id"])
    op.create_index("ix_guardian_notifications_guardian_id", "guardian_notifications", ["guardian_id"])


def downgrade() -> None:
    op.drop_index("ix_guardian_notifications_guardian_id", table_name="guardian_notifications")
    op.drop_index("ix_guardian_notifications_patient_id", table_name="guardian_notifications")
    op.drop_index("ix_guardian_notifications_notification_id", table_name="guardian_notifications")
    op.drop_table("guardian_notifications")

    op.drop_index("ix_guardian_chat_messages_guardian_id", table_name="guardian_chat_messages")
    op.drop_index("ix_guardian_chat_messages_patient_id", table_name="guardian_chat_messages")
    op.drop_table("guardian_chat_messages")

    op.drop_column("session_analytics_history", "termination_reason")
    op.drop_column("session_analytics_history", "duration_sec")
    op.drop_column("session_analytics_history", "session_mode")
    op.drop_column("patients_state", "diagnostic_completed")
