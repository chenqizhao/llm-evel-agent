"""Initial migration - create all tables.

Revision ID: 001
Revises:
Create Date: 2026-01-30

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create users table
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_users_email', 'users', ['email'], unique=True)
    op.create_index('ix_users_id', 'users', ['id'])

    # Create projects table
    op.create_table(
        'projects',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('owner_user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.ForeignKeyConstraint(['owner_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_projects_id', 'projects', ['id'])
    op.create_index('ix_projects_owner_user_id', 'projects', ['owner_user_id'])

    # Create datasets table
    op.create_table(
        'datasets',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('storage_uri', sa.Text(), nullable=False),
        sa.Column('format', sa.String(50), nullable=False, server_default='jsonl'),
        sa.Column('row_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('schema_json', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_datasets_id', 'datasets', ['id'])
    op.create_index('ix_datasets_project_id', 'datasets', ['project_id'])

    # Create suites table
    op.create_table(
        'suites',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('dataset_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('target_type', sa.String(50), nullable=False, server_default='PROMPT_TEMPLATE'),
        sa.Column('target_config_json', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('evaluator_config_json', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(['dataset_id'], ['datasets.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_suites_id', 'suites', ['id'])
    op.create_index('ix_suites_project_id', 'suites', ['project_id'])
    op.create_index('ix_suites_dataset_id', 'suites', ['dataset_id'])

    # Create versions table
    op.create_table(
        'versions',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('suite_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('label', sa.String(255), nullable=False),
        sa.Column('config_json', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(['suite_id'], ['suites.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_versions_id', 'versions', ['id'])
    op.create_index('ix_versions_suite_id', 'versions', ['suite_id'])

    # Create runs table
    op.create_table(
        'runs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('suite_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('baseline_version_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('candidate_version_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('status', sa.String(50), nullable=False, server_default='PENDING'),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('summary_json', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['baseline_version_id'], ['versions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['candidate_version_id'], ['versions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['suite_id'], ['suites.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_runs_id', 'runs', ['id'])
    op.create_index('ix_runs_suite_id', 'runs', ['suite_id'])
    op.create_index('ix_runs_baseline_version_id', 'runs', ['baseline_version_id'])
    op.create_index('ix_runs_candidate_version_id', 'runs', ['candidate_version_id'])
    op.create_index('ix_runs_status', 'runs', ['status'])

    # Create run_cases table
    op.create_table(
        'run_cases',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('run_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('case_id', sa.String(255), nullable=False),
        sa.Column('status', sa.String(50), nullable=False, server_default='PENDING'),
        sa.Column('baseline_artifact_uri', sa.Text(), nullable=True),
        sa.Column('candidate_artifact_uri', sa.Text(), nullable=True),
        sa.Column('metrics_json', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('pass_fail', sa.Boolean(), nullable=True),
        sa.Column('fail_reasons_json', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('latency_ms_baseline', sa.Float(), nullable=True),
        sa.Column('latency_ms_candidate', sa.Float(), nullable=True),
        sa.Column('tokens_baseline', sa.Integer(), nullable=True),
        sa.Column('tokens_candidate', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['run_id'], ['runs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_run_cases_id', 'run_cases', ['id'])
    op.create_index('ix_run_cases_run_id', 'run_cases', ['run_id'])
    op.create_index('ix_run_cases_case_id', 'run_cases', ['case_id'])


def downgrade() -> None:
    op.drop_table('run_cases')
    op.drop_table('runs')
    op.drop_table('versions')
    op.drop_table('suites')
    op.drop_table('datasets')
    op.drop_table('projects')
    op.drop_table('users')
