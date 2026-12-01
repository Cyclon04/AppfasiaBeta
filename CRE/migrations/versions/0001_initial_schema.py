"""initial schema for CRE domain tables and pgvector

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-10-21 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = '0001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Enable pgvector extension
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    # 2. Table: resources_dictionary
    op.create_table(
        'resources_dictionary',
        sa.Column('atom_id', sa.String(length=64), nullable=False),
        sa.Column('target_phoneme', sa.String(length=16), nullable=True),
        sa.Column('suggested_level', sa.Integer(), nullable=False),
        sa.Column('semantic_category', sa.String(length=64), nullable=False),
        sa.Column('articulation_difficulty', sa.String(length=16), nullable=False),
        sa.Column('template', sa.String(length=64), nullable=False),
        sa.Column('hardware', sa.String(length=8), nullable=False),
        sa.Column('target_metric', sa.String(length=16), nullable=False),
        sa.Column('config', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('atom_id')
    )
    op.create_index(
        'ix_resources_dictionary_level_phoneme',
        'resources_dictionary',
        ['suggested_level', 'target_phoneme'],
        unique=False
    )
    op.create_index(
        'ix_resources_dictionary_template_hardware',
        'resources_dictionary',
        ['template', 'hardware'],
        unique=False
    )
    op.create_index(
        'ix_resources_dictionary_semantic_category',
        'resources_dictionary',
        ['semantic_category'],
        unique=False
    )

    # 3. Table: patients_state
    op.create_table(
        'patients_state',
        sa.Column('patient_id', sa.String(length=64), nullable=False),
        sa.Column('current_level', sa.Integer(), nullable=False),
        sa.Column('consecutive_deficitary_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('last_evaluation_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('active_lag_tickets', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('patient_id')
    )

    # 4. Table: spaced_repetition_queue
    op.create_table(
        'spaced_repetition_queue',
        sa.Column('item_id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('patient_id', sa.String(length=64), nullable=False),
        sa.Column('atom_id', sa.String(length=64), nullable=False),
        sa.Column('target_phoneme', sa.String(length=16), nullable=True),
        sa.Column('interval_stage', sa.String(length=16), nullable=False),
        sa.Column('scheduled_for', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=16), server_default='PENDING', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['patient_id'], ['patients_state.patient_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('item_id')
    )
    op.create_index(
        'ix_srs_patient_schedule_status',
        'spaced_repetition_queue',
        ['patient_id', 'scheduled_for', 'status'],
        unique=False
    )

    # 5. Table: patient_clinical_memory (pgvector 768)
    op.create_table(
        'patient_clinical_memory',
        sa.Column('memory_id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('patient_id', sa.String(length=64), nullable=False),
        sa.Column('session_id', sa.String(length=64), nullable=False),
        sa.Column('rag_summary', sa.Text(), nullable=False),
        sa.Column('embedding', Vector(768), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['patient_id'], ['patients_state.patient_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('memory_id')
    )
    op.create_index(
        'ix_clinical_memory_session_id',
        'patient_clinical_memory',
        ['session_id'],
        unique=False
    )
    op.create_index(
        'ix_clinical_memory_embedding_hnsw',
        'patient_clinical_memory',
        ['embedding'],
        unique=False,
        postgresql_using='hnsw',
        postgresql_with={'m': 16, 'ef_construction': 64},
        postgresql_ops={'embedding': 'vector_cosine_ops'}
    )

    # 6. Table: telemetry_logs (JSONB + GIN)
    op.create_table(
        'telemetry_logs',
        sa.Column('session_id', sa.String(length=64), nullable=False),
        sa.Column('patient_id', sa.String(length=64), nullable=False),
        sa.Column('raw_log', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('status', sa.String(length=32), server_default='RECEIVED', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('session_id')
    )
    op.create_index('ix_telemetry_logs_patient_id', 'telemetry_logs', ['patient_id'], unique=False)
    op.create_index('ix_telemetry_logs_status', 'telemetry_logs', ['status'], unique=False)
    op.create_index(
        'ix_telemetry_logs_raw_log_gin',
        'telemetry_logs',
        ['raw_log'],
        unique=False,
        postgresql_using='gin'
    )

    # 7. Table: session_recipes (JSONB + GIN)
    op.create_table(
        'session_recipes',
        sa.Column('session_id', sa.String(length=64), nullable=False),
        sa.Column('patient_id', sa.String(length=64), nullable=False),
        sa.Column('mode', sa.String(length=32), server_default='REGULAR_LESSON', nullable=False),
        sa.Column('recipe', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('session_id')
    )
    op.create_index('ix_session_recipes_patient_id', 'session_recipes', ['patient_id'], unique=False)
    op.create_index(
        'ix_session_recipes_recipe_gin',
        'session_recipes',
        ['recipe'],
        unique=False,
        postgresql_using='gin'
    )

    # 8. Table: clinical_evaluations
    op.create_table(
        'clinical_evaluations',
        sa.Column('session_id', sa.String(length=64), nullable=False),
        sa.Column('patient_id', sa.String(length=64), nullable=False),
        sa.Column('evaluation_output', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('session_id')
    )
    op.create_index('ix_clinical_evaluations_patient_id', 'clinical_evaluations', ['patient_id'], unique=False)


def downgrade() -> None:
    op.drop_table('clinical_evaluations')
    op.drop_table('session_recipes')
    op.drop_table('telemetry_logs')
    op.drop_table('patient_clinical_memory')
    op.drop_table('spaced_repetition_queue')
    op.drop_table('patients_state')
    op.drop_table('resources_dictionary')
    op.execute("DROP EXTENSION IF EXISTS vector CASCADE;")
