from app.modules.contracts import MigrationSpec, ModuleDefinition
from app.modules.geo.routes import router

definition = ModuleDefinition(
    code="geo",
    version="0.1.0",
    dependencies=("platform",),
    routers=(router,),
    api_prefix="/api/v1/geo",
    permission_prefix="geo",
    migration=MigrationSpec(
        namespace="geo",
        schema="geo",
        owned_tables=("brand", "competitor", "prompt", "provider_connection", "monitoring_run", "answer_snapshot"),
    ),
    menus=(
        "geo:menu:root", "geo:dashboard:read",
        "geo:brand:list", "geo:brand:create", "geo:brand:update", "geo:brand:delete",
        "geo:competitor:list", "geo:competitor:create", "geo:competitor:update", "geo:competitor:delete",
        "geo:prompt:list", "geo:prompt:create", "geo:prompt:update", "geo:prompt:delete",
        "geo:provider:list", "geo:provider:create", "geo:provider:update", "geo:provider:delete",
        "geo:run:list", "geo:report:list",
    ),
)
