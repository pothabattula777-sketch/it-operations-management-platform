"""m4 decision support

Revision ID: 0003_m4
Revises: 0002_m2
"""
from alembic import op
import sqlalchemy as sa


revision = '0003_m4'
down_revision = '0002_m2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('decision_scans',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('run_at', sa.DateTime(), nullable=False),
    sa.Column('run_by_user_id', sa.Integer(), nullable=True),
    sa.Column('params_json', sa.Text(), nullable=False),
    sa.Column('created', sa.Integer(), nullable=False),
    sa.Column('updated', sa.Integer(), nullable=False),
    sa.Column('resolved', sa.Integer(), nullable=False),
    sa.Column('total_open', sa.Integer(), nullable=False),
    sa.Column('skipped_json', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['run_by_user_id'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('recommendations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('fingerprint', sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column('rule_code', sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column('category', sa.String(length=40), nullable=True))
        batch_op.add_column(sa.Column('entity_type', sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column('entity_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('entity_label', sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column('project_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('team_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('evidence_json', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('last_seen_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('resolved_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('reviewed_by_user_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('reviewed_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('review_note', sa.Text(), nullable=True))
        batch_op.create_index(batch_op.f('ix_recommendations_project_id'), ['project_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_recommendations_rule_code'), ['rule_code'], unique=False)
        batch_op.create_index(batch_op.f('ix_recommendations_team_id'), ['team_id'], unique=False)
        batch_op.create_unique_constraint('uq_recommendations_fingerprint', ['fingerprint'])
        batch_op.create_foreign_key('fk_recommendations_reviewed_by', 'users', ['reviewed_by_user_id'], ['id'])



def downgrade() -> None:
    with op.batch_alter_table('recommendations', schema=None) as batch_op:
        batch_op.drop_constraint('fk_recommendations_reviewed_by', type_='foreignkey')
        batch_op.drop_constraint('uq_recommendations_fingerprint', type_='unique')
        batch_op.drop_index(batch_op.f('ix_recommendations_team_id'))
        batch_op.drop_index(batch_op.f('ix_recommendations_rule_code'))
        batch_op.drop_index(batch_op.f('ix_recommendations_project_id'))
        for col in ('review_note', 'reviewed_at', 'reviewed_by_user_id', 'resolved_at', 'last_seen_at', 'evidence_json',
                    'team_id', 'project_id', 'entity_label', 'entity_id', 'entity_type', 'category', 'rule_code', 'fingerprint'):
            batch_op.drop_column(col)
    op.drop_table('decision_scans')
