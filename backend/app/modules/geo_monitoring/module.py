"""Composition contract for the GEO persistence module."""

from app.modules.contracts import MigrationSpec, ModuleDefinition  # noqa: I001
from app.modules.geo_monitoring.api import prompts, runs
from app.modules.geo_monitoring.infrastructure.models import GEO_TENANT_MODELS
from app.modules.geo_monitoring.permissions import MODULE_CODE, PERMISSION_PREFIX


definition = ModuleDefinition(
    code=MODULE_CODE,
    version="0.1.0",
    dependencies=("platform",),
    routers=(prompts.router, runs.router),
    api_prefix="/api/v1/geo",
    permission_prefix=PERMISSION_PREFIX,
    migration=MigrationSpec(
        namespace=MODULE_CODE,
        schema="geo",
        owned_tables=tuple(model.__table__.name for model in GEO_TENANT_MODELS),
    ),
    tenant_owned_models=GEO_TENANT_MODELS,
)
