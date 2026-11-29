from sqlalchemy import text
from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import engine
from app.main import app
from app.core.tenancy import DEFAULT_TENANT_ID
from app.modules.access import filter_module_scoped_permissions, get_runtime_manifest
from app.modules.registry import get_module_definitions
from app.platform.core.authorization_models import Menu


def test_geo_edition_excludes_unrelated_business_modules() -> None:
    assert settings.APP_EDITION == "geo"
    manifest = get_runtime_manifest()
    assert manifest.edition == "geo"
    codes = {module.code for module in manifest.modules}
    assert "platform" in codes
    assert not codes.intersection({"erp", "items"})
    assert not {"erp", "items"}.intersection(get_module_definitions())
    paths = app.openapi()["paths"]
    assert not any(
        path.startswith(("/api/v1/erp", "/api/v1/items")) for path in paths
    )
    with Session(engine) as session:
        assert session.exec(
            text("SELECT to_regclass('public.alembic_version_items')")
        ).one()[0] is None
        assert session.exec(
            text("SELECT to_regclass('public.alembic_version_erp')")
        ).one()[0] is None


def test_geo_seed_has_no_legacy_business_navigation(db: Session) -> None:
    menus = db.exec(select(Menu)).all()
    assert menus
    assert not any(
        (menu.route_path or "").startswith(("/erp", "/items"))
        or (menu.permission_code or "").startswith(("erp:", "business:item:"))
        or (menu.component or "").startswith(("#/modules/erp/", "#/modules/items/"))
        for menu in menus
    )


def test_retired_permissions_fail_closed_even_for_stale_grants(db: Session) -> None:
    assert filter_module_scoped_permissions(
        session=db,
        tenant_id=DEFAULT_TENANT_ID,
        permission_codes=["erp:product:query", "business:item:list", "dashboard:view"],
    ) == ["dashboard:view"]
