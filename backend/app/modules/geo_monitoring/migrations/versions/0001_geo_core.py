"""Create GEO monitoring tables and fail-closed tenant isolation."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "geo_0001_core"
down_revision = None
branch_labels = None
depends_on = None

_TABLES = ("prompt", "monitor_run", "monitor_sample", "provider_attempt", "evidence")


def tenant_columns():
    return (
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
    )


def upgrade() -> None:
    op.execute("CREATE SCHEMA geo")
    op.create_table(
        "prompt",
        *tenant_columns(),
        sa.Column("prompt_key", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("locale", sa.String(35), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("tenant_id", "id", name="uq_geo_prompt_tenant_id"),
        sa.UniqueConstraint(
            "tenant_id", "prompt_key", "version", name="uq_geo_prompt_version"
        ),
        sa.CheckConstraint("version > 0", name="ck_geo_prompt_version"),
        sa.CheckConstraint("length(trim(text)) > 0", name="ck_geo_prompt_text"),
        schema="geo",
    )
    op.create_table(
        "monitor_run",
        *tenant_columns(),
        sa.Column("prompt_version_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("requested_samples", sa.Integer(), nullable=False),
        sa.Column("surface_id", sa.String(100), nullable=False),
        sa.Column("sampling_method", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.UniqueConstraint("tenant_id", "id", name="uq_geo_run_tenant_id"),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_geo_run_idempotency"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "prompt_version_id"], ["geo.prompt.tenant_id", "geo.prompt.id"],
            name="fk_geo_run_prompt_tenant",
        ),
        sa.CheckConstraint("requested_samples > 0", name="ck_geo_run_sample_count"),
        sa.CheckConstraint(
            "status IN ('queued','running','succeeded','partial','failed','cancelled')",
            name="ck_geo_run_status",
        ),
        schema="geo",
    )
    op.create_index(
        "ix_geo_run_tenant_created", "monitor_run", ["tenant_id", "created_at"], schema="geo"
    )
    op.create_table(
        "monitor_sample",
        *tenant_columns(),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("sample_index", sa.Integer(), nullable=False),
        sa.Column("surface_kind", sa.String(32), nullable=False),
        sa.Column("surface_id", sa.String(100), nullable=False),
        sa.Column("retrieval_provider", sa.String(64)),
        sa.Column("generation_provider", sa.String(64)),
        sa.Column("model_id", sa.String(128)),
        sa.Column("model_version", sa.String(128)),
        sa.Column("protocol", sa.String(64), nullable=False),
        sa.Column("search_mode", sa.String(64)),
        sa.Column("region", sa.String(64)),
        sa.Column("locale", sa.String(35), nullable=False),
        sa.Column("sampling_method", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("lease_owner", sa.String(128)),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("answer_text", sa.String()),
        sa.Column("parser_version", sa.String(64)),
        sa.UniqueConstraint("tenant_id", "id", name="uq_geo_sample_tenant_id"),
        sa.UniqueConstraint("tenant_id", "run_id", "sample_index", name="uq_geo_sample_number"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "run_id"], ["geo.monitor_run.tenant_id", "geo.monitor_run.id"],
            name="fk_geo_sample_run_tenant",
        ),
        sa.CheckConstraint("sample_index > 0", name="ck_geo_sample_number"),
        sa.CheckConstraint(
            "surface_kind IN ('model_grounded_api','search_results_api',"
            "'consumer_surface_sample')", name="ck_geo_sample_surface",
        ),
        sa.CheckConstraint(
            "status IN ('queued','leased','running','succeeded','retry_wait',"
            "'failed','unknown_outcome','cancelled')", name="ck_geo_sample_status",
        ),
        sa.CheckConstraint(
            "(lease_owner IS NULL) = (lease_expires_at IS NULL)",
            name="ck_geo_sample_lease_pair",
        ),
        schema="geo",
    )
    op.create_index(
        "ix_geo_sample_claim", "monitor_sample",
        ["tenant_id", "status", "next_attempt_at"], schema="geo",
    )
    op.create_table(
        "provider_attempt",
        *tenant_columns(),
        sa.Column("sample_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("provider_request_id", sa.String(255)),
        sa.Column("http_status", sa.Integer()),
        sa.Column("error_code", sa.String(100)),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("usage", JSONB()),
        sa.Column("cost_status", sa.String(16), nullable=False),
        sa.Column("cost_amount", sa.Numeric(20, 8)),
        sa.Column("currency", sa.String(3)),
        sa.Column("pricing_version", sa.String(64)),
        sa.Column("raw_response", JSONB()),
        sa.UniqueConstraint("tenant_id", "id", name="uq_geo_attempt_tenant_id"),
        sa.UniqueConstraint(
            "tenant_id", "sample_id", "attempt_no", name="uq_geo_attempt_number"
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sample_id"],
            ["geo.monitor_sample.tenant_id", "geo.monitor_sample.id"],
            name="fk_geo_attempt_sample_tenant",
        ),
        sa.CheckConstraint("attempt_no > 0", name="ck_geo_attempt_number"),
        sa.CheckConstraint("duration_ms >= 0", name="ck_geo_attempt_duration"),
        sa.CheckConstraint(
            "cost_status IN ('reported','estimated','unknown')",
            name="ck_geo_attempt_cost_status",
        ),
        sa.CheckConstraint(
            "(cost_status = 'unknown' AND cost_amount IS NULL) OR "
            "(cost_status IN ('reported','estimated') AND cost_amount IS NOT NULL "
            "AND cost_amount >= 0 AND currency IS NOT NULL)",
            name="ck_geo_attempt_cost_value",
        ),
        schema="geo",
    )
    op.create_table(
        "evidence",
        *tenant_columns(),
        sa.Column("sample_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_kind", sa.String(40), nullable=False),
        sa.Column("source_key", sa.String(128), nullable=False),
        sa.Column("url", sa.String()),
        sa.Column("normalized_url", sa.String()),
        sa.Column("domain", sa.String(253)),
        sa.Column("title", sa.String()),
        sa.Column("snippet", sa.String()),
        sa.Column("answer_start", sa.Integer()),
        sa.Column("answer_end", sa.Integer()),
        sa.Column("position", sa.Integer()),
        sa.Column("raw_metadata", JSONB()),
        sa.UniqueConstraint("tenant_id", "id", name="uq_geo_evidence_tenant_id"),
        sa.UniqueConstraint(
            "tenant_id", "sample_id", "evidence_kind", "source_key",
            name="uq_geo_evidence_source",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "sample_id"],
            ["geo.monitor_sample.tenant_id", "geo.monitor_sample.id"],
            name="fk_geo_evidence_sample_tenant",
        ),
        sa.CheckConstraint(
            "evidence_kind IN ('provider_search_result','provider_answer_citation',"
            "'text_extracted_url','manual_observation')", name="ck_geo_evidence_kind",
        ),
        sa.CheckConstraint(
            "(answer_start IS NULL AND answer_end IS NULL) OR "
            "(answer_start IS NOT NULL AND answer_end IS NOT NULL "
            "AND answer_start >= 0 AND answer_end > answer_start "
            "AND evidence_kind = 'provider_answer_citation')",
            name="ck_geo_evidence_span",
        ),
        sa.CheckConstraint("position > 0", name="ck_geo_evidence_position"),
        schema="geo",
    )
    op.execute("""
        CREATE FUNCTION geo.reject_tenant_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
                RAISE EXCEPTION 'tenant_id is immutable' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    predicate = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
    for table in _TABLES:
        op.execute(f"ALTER TABLE geo.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE geo.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON geo.{table} "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )
        op.execute(
            f"CREATE TRIGGER immutable_tenant BEFORE UPDATE OF tenant_id ON geo.{table} "
            "FOR EACH ROW EXECUTE FUNCTION geo.reject_tenant_change()"
        )


def downgrade() -> None:
    for table in reversed(_TABLES):
        op.drop_table(table, schema="geo")
    op.execute("DROP FUNCTION geo.reject_tenant_change()")
    op.execute("DROP SCHEMA geo")
