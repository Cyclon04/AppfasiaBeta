"""guardians and patient demographics expansion

Revision ID: 0002_guardians_and_patient_demographics
Revises: 0001_initial_schema
Create Date: 2026-10-28 20:30:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '0002_guardians_and_patient_demographics'
down_revision: Union[str, None] = '0001_initial_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create guardians table
    op.create_table(
        'guardians',
        sa.Column('guardian_id', sa.String(length=64), nullable=False),
        sa.Column('email', sa.String(length=128), nullable=False),
        sa.Column('hashed_password', sa.String(length=256), nullable=False),
        sa.Column('full_name', sa.String(length=128), nullable=False),
        sa.Column('phone', sa.String(length=32), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('guardian_id')
    )
    op.create_index('ix_guardians_email', 'guardians', ['email'], unique=True)

    # 2. Add demographic fields to patients_state
    op.add_column('patients_state', sa.Column('first_name', sa.String(length=64), nullable=True))
    op.add_column('patients_state', sa.Column('last_name', sa.String(length=64), nullable=True))
    op.add_column('patients_state', sa.Column('birth_date', sa.Date(), nullable=True))
    op.add_column('patients_state', sa.Column('diagnosis_notes', sa.Text(), nullable=True))
    op.add_column('patients_state', sa.Column('guardian_id', sa.String(length=64), nullable=True))
    op.add_column('patients_state', sa.Column('avatar_id', sa.String(length=32), server_default='avatar_explorer', nullable=False))
    op.add_column('patients_state', sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False))

    op.create_foreign_key(
        'fk_patients_state_guardian_id',
        'patients_state', 'guardians',
        ['guardian_id'], ['guardian_id'],
        ondelete='SET NULL'
    )
    op.create_index('ix_patients_state_guardian_id', 'patients_state', ['guardian_id'], unique=False)


def downgrade() -> None:
    op.drop_constraint('fk_patients_state_guardian_id', 'patients_state', type_='foreignkey')
    op.drop_index('ix_patients_state_guardian_id', table_name='patients_state')
    op.drop_column('patients_state', 'is_active')
    op.drop_column('patients_state', 'avatar_id')
    op.drop_column('patients_state', 'guardian_id')
    op.drop_column('patients_state', 'diagnosis_notes')
    op.drop_column('patients_state', 'birth_date')
    op.drop_column('patients_state', 'last_name')
    op.drop_column('patients_state', 'first_name')
    op.drop_index('ix_guardians_email', table_name='guardians')
    op.drop_table('guardians')
