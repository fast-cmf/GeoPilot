from sqlalchemy import ForeignKeyConstraint, UniqueConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.modules.contracts import TenantOwned
from app.modules.geo_monitoring.infrastructure.models import GEO_TENANT_MODELS


def test_geo_models_have_explicit_schema_and_tenant_ownership() -> None:
    assert {model.__table__.name for model in GEO_TENANT_MODELS} == {
        "prompt", "monitor_run", "monitor_sample", "provider_attempt", "evidence"
    }
    for model in GEO_TENANT_MODELS:
        assert issubclass(model, TenantOwned)
        table = model.__table__
        assert table.schema == "geo"
        assert not table.c.tenant_id.nullable
        assert not table.c.id.nullable
        assert any(
            isinstance(constraint, UniqueConstraint)
            and tuple(constraint.columns.keys()) == ("tenant_id", "id")
            for constraint in table.constraints
        )
        ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))
        assert "CREATE TABLE geo." in ddl
        assert "tenant_id UUID NOT NULL" in ddl


def test_geo_parent_references_are_tenant_bound() -> None:
    for model in GEO_TENANT_MODELS[1:]:
        references = [
            constraint for constraint in model.__table__.constraints
            if isinstance(constraint, ForeignKeyConstraint)
            and len(constraint.elements) == 2
        ]
        assert len(references) == 1
        reference = references[0]
        assert reference.elements[0].parent.name == "tenant_id"
        assert reference.elements[0].target_fullname.startswith("geo.")
        assert reference.elements[0].target_fullname.endswith(".tenant_id")
        assert reference.elements[1].target_fullname.endswith(".id")
