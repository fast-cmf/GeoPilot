from sqlalchemy import text
from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.main import app
from app.modules.access import get_runtime_manifest


def test_geo_edition_excludes_unrelated_business_modules() -> None:
    assert settings.APP_EDITION == "geo"
    manifest = get_runtime_manifest()
    assert manifest.edition == "geo"
    codes = {module.code for module in manifest.modules}
    assert "platform" in codes
    assert not codes.intersection({"erp", "items"})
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
