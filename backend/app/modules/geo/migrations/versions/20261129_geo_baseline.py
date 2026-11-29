"""Create the GEO tenant-owned domain schema with forced row-level security."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "geo_baseline_20261129"
down_revision = None
branch_labels = ("geo",)
depends_on = None
TENANT_TABLES = ("brand", "competitor", "prompt", "provider_connection", "monitoring_run", "answer_snapshot")


def enable_tenant_rls(table: str) -> None:
    policy = f"geo_{table}_tenant_isolation"
    op.execute(f"ALTER TABLE geo.{table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE geo.{table} FORCE ROW LEVEL SECURITY")
    op.execute(f"DROP POLICY IF EXISTS {policy} ON geo.{table}")
    op.execute(f"""CREATE POLICY {policy} ON geo.{table}
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)""")


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS geo")
    op.create_table("brand",
        sa.Column("id", sa.Uuid(), nullable=False), sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(160), nullable=False), sa.Column("website_url", sa.String(500)),
        sa.Column("industry", sa.String(120)), sa.Column("description", sa.String(4000)),
        sa.Column("aliases", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False), sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("tenant_id", "name", name="uq_geo_brand_tenant_name"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_geo_brand_id_tenant_id"), schema="geo")
    op.create_index("ix_geo_brand_tenant_id", "brand", ["tenant_id"], schema="geo")

    op.create_table("competitor",
        sa.Column("id", sa.Uuid(), nullable=False), sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("brand_id", sa.Uuid(), nullable=False), sa.Column("name", sa.String(160), nullable=False),
        sa.Column("website_url", sa.String(500)), sa.Column("description", sa.String(2000)),
        sa.Column("is_active", sa.Boolean(), nullable=False), sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_id", "tenant_id"], ["geo.brand.id", "geo.brand.tenant_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("tenant_id", "brand_id", "name", name="uq_geo_competitor_tenant_brand_name"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_geo_competitor_id_tenant_id"), schema="geo")
    op.create_index("ix_geo_competitor_tenant_id", "competitor", ["tenant_id"], schema="geo")
    op.create_index("ix_geo_competitor_brand_id", "competitor", ["brand_id"], schema="geo")

    op.create_table("prompt",
        sa.Column("id", sa.Uuid(), nullable=False), sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("brand_id", sa.Uuid(), nullable=False), sa.Column("prompt_text", sa.String(2000), nullable=False),
        sa.Column("prompt_hash", sa.String(64), nullable=False), sa.Column("topic", sa.String(120)),
        sa.Column("intent", sa.String(40), nullable=False), sa.Column("locale", sa.String(20), nullable=False),
        sa.Column("country_code", sa.String(2), nullable=False), sa.Column("frequency_hours", sa.Integer(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False), sa.Column("next_run_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", sa.Uuid(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_id", "tenant_id"], ["geo.brand.id", "geo.brand.tenant_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("tenant_id", "brand_id", "prompt_hash", name="uq_geo_prompt_tenant_brand_hash"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_geo_prompt_id_tenant_id"), schema="geo")
    op.create_index("ix_geo_prompt_tenant_id", "prompt", ["tenant_id"], schema="geo")
    op.create_index("ix_geo_prompt_brand_id", "prompt", ["brand_id"], schema="geo")
    op.create_index("ix_geo_prompt_next_run_at", "prompt", ["next_run_at"], schema="geo")

    op.create_table("provider_connection",
        sa.Column("id", sa.Uuid(), nullable=False), sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("provider_code", sa.String(40), nullable=False), sa.Column("model_name", sa.String(120), nullable=False),
        sa.Column("display_name", sa.String(160), nullable=False), sa.Column("api_key_ciphertext", sa.String(4096), nullable=False),
        sa.Column("api_key_hint", sa.String(4), nullable=False), sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("last_tested_at", sa.DateTime(timezone=True)), sa.Column("last_test_status", sa.String(40)),
        sa.Column("created_by", sa.Uuid(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("tenant_id", "provider_code", "model_name", name="uq_geo_provider_tenant_provider_model"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_geo_provider_id_tenant_id"), schema="geo")
    op.create_index("ix_geo_provider_connection_tenant_id", "provider_connection", ["tenant_id"], schema="geo")

    op.create_table("monitoring_run",
        sa.Column("id", sa.Uuid(), nullable=False), sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("brand_id", sa.Uuid(), nullable=False), sa.Column("status", sa.String(24), nullable=False),
        sa.Column("trigger_source", sa.String(24), nullable=False), sa.Column("prompt_count", sa.Integer(), nullable=False),
        sa.Column("provider_count", sa.Integer(), nullable=False), sa.Column("total_queries", sa.Integer(), nullable=False),
        sa.Column("completed_queries", sa.Integer(), nullable=False), sa.Column("failed_queries", sa.Integer(), nullable=False),
        sa.Column("total_prompt_tokens", sa.Integer(), nullable=False), sa.Column("total_completion_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Numeric(14, 6), nullable=False), sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)), sa.Column("error_summary", sa.String(2000)),
        sa.Column("created_by", sa.Uuid(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["brand_id", "tenant_id"], ["geo.brand.id", "geo.brand.tenant_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("id", "tenant_id", name="uq_geo_run_id_tenant_id"), schema="geo")
    op.create_index("ix_geo_monitoring_run_tenant_id", "monitoring_run", ["tenant_id"], schema="geo")
    op.create_index("ix_geo_monitoring_run_brand_id", "monitoring_run", ["brand_id"], schema="geo")
    op.create_index("ix_geo_monitoring_run_status", "monitoring_run", ["status"], schema="geo")

    op.create_table("answer_snapshot",
        sa.Column("id", sa.Uuid(), nullable=False), sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False), sa.Column("brand_id", sa.Uuid(), nullable=False),
        sa.Column("prompt_id", sa.Uuid(), nullable=False), sa.Column("provider_connection_id", sa.Uuid(), nullable=False),
        sa.Column("provider_code", sa.String(40), nullable=False), sa.Column("model_name", sa.String(120), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False), sa.Column("brand_mentioned", sa.Boolean(), nullable=False),
        sa.Column("mention_position", sa.Integer()), sa.Column("sentiment", sa.String(24), nullable=False),
        sa.Column("cited_sources", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("response_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False), sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Numeric(14, 6), nullable=False), sa.Column("latency_ms", sa.Integer()),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id", "tenant_id"], ["geo.monitoring_run.id", "geo.monitoring_run.tenant_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["brand_id", "tenant_id"], ["geo.brand.id", "geo.brand.tenant_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prompt_id", "tenant_id"], ["geo.prompt.id", "geo.prompt.tenant_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["provider_connection_id", "tenant_id"], ["geo.provider_connection.id", "geo.provider_connection.tenant_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("tenant_id", "run_id", "prompt_id", "provider_connection_id", name="uq_geo_answer_run_prompt_provider"),
        sa.UniqueConstraint("id", "tenant_id", name="uq_geo_answer_id_tenant_id"), schema="geo")
    for col in ("tenant_id", "run_id", "brand_id", "prompt_id", "provider_connection_id"):
        op.create_index(f"ix_geo_answer_snapshot_{col}", "answer_snapshot", [col], schema="geo")
    for table in TENANT_TABLES:
        enable_tenant_rls(table)


def downgrade() -> None:
    for table in reversed(TENANT_TABLES):
        policy = f"geo_{table}_tenant_isolation"
        op.execute(f"DROP POLICY IF EXISTS {policy} ON geo.{table}")
        op.execute(f"ALTER TABLE geo.{table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE geo.{table} DISABLE ROW LEVEL SECURITY")
        op.drop_table(table, schema="geo")
    op.execute("DROP SCHEMA IF EXISTS geo")
