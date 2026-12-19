"""hardening v2: risk/incident/near-miss/audit/emergency evidence fields

Adds, in one migration:
  * risk_assessments.raw_score / risk_probability / probability_calibrated / vehicle_class
  * near_miss_events.dedup_key / device_id / observed_at
  * risk_hotspots.event_type_counts / exposure_passes / cell_key / window_days / window_start
  * crash_incidents.severity_basis / estimated_victims
  * incident_evidence.device_id / signature_valid / observed_at
  * hospitals.ed_beds_available / ed_capacity / diversion / availability_source
  * hospital_capabilities.verified_at / source
  * sensors.device_secret_hash
  * audit_logs.prev_hash / entry_hash (tamper-evident chain)
  * idempotency_keys and consent_records tables

Revision ID: c1a2b3d4e5f6
Revises: b7c1d2e3f4a5
Create Date: 2026-12-19
"""
from alembic import op
import sqlalchemy as sa

revision = 'c1a2b3d4e5f6'
down_revision = 'b7c1d2e3f4a5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- risk assessments -------------------------------------------------
    op.add_column('risk_assessments', sa.Column('raw_score', sa.Float(), nullable=True))
    op.add_column('risk_assessments', sa.Column('risk_probability', sa.Float(), nullable=True))
    op.add_column('risk_assessments', sa.Column('probability_calibrated', sa.Boolean(), nullable=True))
    op.add_column('risk_assessments', sa.Column('vehicle_class', sa.String(length=24), nullable=True))

    # --- near-miss events -------------------------------------------------
    op.add_column('near_miss_events', sa.Column('dedup_key', sa.String(length=80), nullable=True))
    op.add_column('near_miss_events', sa.Column('device_id', sa.String(length=64), nullable=True))
    op.add_column('near_miss_events', sa.Column('observed_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_near_miss_events_dedup_key'), 'near_miss_events', ['dedup_key'], unique=False)

    # --- hotspots ---------------------------------------------------------
    op.add_column('risk_hotspots', sa.Column('event_type_counts', sa.Text(), nullable=True))
    op.add_column('risk_hotspots', sa.Column('exposure_passes', sa.Integer(), nullable=True))
    op.add_column('risk_hotspots', sa.Column('cell_key', sa.String(length=32), nullable=True))
    op.add_column('risk_hotspots', sa.Column('window_days', sa.Integer(), nullable=True))
    op.add_column('risk_hotspots', sa.Column('window_start', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_risk_hotspots_cell_key'), 'risk_hotspots', ['cell_key'], unique=False)

    # --- incidents --------------------------------------------------------
    op.add_column('crash_incidents', sa.Column('severity_basis', sa.Text(), nullable=True))
    op.add_column('crash_incidents', sa.Column('estimated_victims', sa.Integer(), nullable=True))
    op.add_column('incident_evidence', sa.Column('device_id', sa.String(length=64), nullable=True))
    op.add_column('incident_evidence', sa.Column('signature_valid', sa.Boolean(), nullable=True))
    op.add_column('incident_evidence', sa.Column('observed_at', sa.DateTime(timezone=True), nullable=True))

    # --- hospitals --------------------------------------------------------
    op.add_column('hospitals', sa.Column('ed_beds_available', sa.Integer(), nullable=True))
    op.add_column('hospitals', sa.Column('ed_capacity', sa.Integer(), nullable=True))
    op.add_column('hospitals', sa.Column('diversion', sa.Boolean(), nullable=True))
    op.add_column('hospitals', sa.Column('availability_source', sa.String(length=32), nullable=True))
    op.add_column('hospital_capabilities', sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('hospital_capabilities', sa.Column('source', sa.String(length=32), nullable=True))

    # --- sensors ----------------------------------------------------------
    op.add_column('sensors', sa.Column('device_secret_hash', sa.String(length=128), nullable=True))

    # --- audit chain ------------------------------------------------------
    op.add_column('audit_logs', sa.Column('prev_hash', sa.String(length=64), nullable=True))
    op.add_column('audit_logs', sa.Column('entry_hash', sa.String(length=64), nullable=True))
    op.create_index(op.f('ix_audit_logs_entry_hash'), 'audit_logs', ['entry_hash'], unique=False)

    # --- query-path indexes (large-scale telemetry/history) ---------------
    op.create_index('ix_telemetry_segment_observed', 'telemetry_events',
                    ['road_segment_id', 'observed_at'], unique=False)
    op.create_index('ix_near_miss_segment_created', 'near_miss_events',
                    ['road_segment_id', 'created_at'], unique=False)
    op.create_index('ix_risk_assessment_segment_created', 'risk_assessments',
                    ['road_segment_id', 'created_at'], unique=False)

    # --- idempotency ------------------------------------------------------
    op.create_table(
        'idempotency_keys',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('key', sa.String(length=128), nullable=False),
        sa.Column('endpoint', sa.String(length=96), nullable=False),
        sa.Column('request_hash', sa.String(length=64), nullable=True),
        sa.Column('response_status', sa.Integer(), nullable=True),
        sa.Column('response_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('endpoint', 'key', name='uq_idempotency_endpoint_key'),
    )
    op.create_index(op.f('ix_idempotency_keys_created_at'), 'idempotency_keys', ['created_at'], unique=False)

    # --- consent ledger ---------------------------------------------------
    op.create_table(
        'consent_records',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('purpose', sa.String(length=64), nullable=False),
        sa.Column('policy_version', sa.String(length=32), nullable=True),
        sa.Column('granted', sa.Boolean(), nullable=False),
        sa.Column('ip_address', sa.String(64), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_consent_records_user_id'), 'consent_records', ['user_id'], unique=False)
    op.create_index(op.f('ix_consent_records_created_at'), 'consent_records', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_risk_assessment_segment_created', table_name='risk_assessments')
    op.drop_index('ix_near_miss_segment_created', table_name='near_miss_events')
    op.drop_index('ix_telemetry_segment_observed', table_name='telemetry_events')
    op.drop_index(op.f('ix_consent_records_created_at'), table_name='consent_records')
    op.drop_index(op.f('ix_consent_records_user_id'), table_name='consent_records')
    op.drop_table('consent_records')
    op.drop_index(op.f('ix_idempotency_keys_created_at'), table_name='idempotency_keys')
    op.drop_table('idempotency_keys')

    op.drop_index(op.f('ix_audit_logs_entry_hash'), table_name='audit_logs')
    op.drop_column('audit_logs', 'entry_hash')
    op.drop_column('audit_logs', 'prev_hash')

    op.drop_column('sensors', 'device_secret_hash')

    op.drop_column('hospital_capabilities', 'source')
    op.drop_column('hospital_capabilities', 'verified_at')
    op.drop_column('hospitals', 'availability_source')
    op.drop_column('hospitals', 'diversion')
    op.drop_column('hospitals', 'ed_capacity')
    op.drop_column('hospitals', 'ed_beds_available')

    op.drop_column('incident_evidence', 'observed_at')
    op.drop_column('incident_evidence', 'signature_valid')
    op.drop_column('incident_evidence', 'device_id')
    op.drop_column('crash_incidents', 'estimated_victims')
    op.drop_column('crash_incidents', 'severity_basis')

    op.drop_index(op.f('ix_risk_hotspots_cell_key'), table_name='risk_hotspots')
    op.drop_column('risk_hotspots', 'window_start')
    op.drop_column('risk_hotspots', 'window_days')
    op.drop_column('risk_hotspots', 'cell_key')
    op.drop_column('risk_hotspots', 'exposure_passes')
    op.drop_column('risk_hotspots', 'event_type_counts')

    op.drop_index(op.f('ix_near_miss_events_dedup_key'), table_name='near_miss_events')
    op.drop_column('near_miss_events', 'observed_at')
    op.drop_column('near_miss_events', 'device_id')
    op.drop_column('near_miss_events', 'dedup_key')

    op.drop_column('risk_assessments', 'vehicle_class')
    op.drop_column('risk_assessments', 'probability_calibrated')
    op.drop_column('risk_assessments', 'risk_probability')
    op.drop_column('risk_assessments', 'raw_score')
