"""session analytics history and pending tutor context columns

Revision ID: 0003_analytics_and_pending_context
Revises: 0002_guardians_and_patient_demographics
Create Date: 2026-11-01 15:05:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '0003_analytics_and_pending_context'
down_revision: Union[str, None] = '0002_guardians_and_patient_demographics'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create longitudinal session_analytics_history table
    op.create_table(
        'session_analytics_history',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.String(length=64), nullable=False),
        sa.Column('patient_id', sa.String(length=64), nullable=False),
        sa.Column('session_date', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('assigned_level', sa.Integer(), nullable=False),
        sa.Column('ipf_avg', sa.Float(), nullable=False),
        sa.Column('icr', sa.Float(), nullable=False),
        sa.Column('tra_avg', sa.Float(), nullable=False),
        sa.Column('lme', sa.Float(), nullable=False),
        sa.Column('rtl', sa.Float(), nullable=False),
        sa.Column('icg', sa.Float(), nullable=False),
        sa.Column('iac', sa.Float(), nullable=False),
        sa.Column('level_change', sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(['patient_id'], ['patients_state.patient_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(
        'ix_session_analytics_history_session_id',
        'session_analytics_history',
        ['session_id'],
        unique=True
    )
    op.create_index(
        'ix_session_analytics_history_patient_id',
        'session_analytics_history',
        ['patient_id'],
        unique=False
    )

    # 2. Add pending tutor context tags and milestone probes to patients_state
    op.add_column(
        'patients_state',
        sa.Column(
            'pending_context_tags',
            postgresql.JSONB(astext_type=sa.Text()),
            server_default='[]',
            nullable=False,
        ),
    )
    op.add_column(
        'patients_state',
        sa.Column(
            'pending_milestones',
            postgresql.JSONB(astext_type=sa.Text()),
            server_default='[]',
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column('patients_state', 'pending_milestones')
    op.drop_column('patients_state', 'pending_context_tags')
    op.drop_index('ix_session_analytics_history_patient_id', table_name='session_analytics_history')
    op.drop_index('ix_session_analytics_history_session_id', table_name='session_analytics_history')
    op.drop_table('session_analytics_history')
