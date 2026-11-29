import uuid

import pytest
from sqlalchemy import delete, text
from sqlmodel import Session, select

from app.core.database import engine
from app.models import Tenant
from app.modules.geo.infrastructure import GeoBrand, GeoTenantUnitOfWork, TenantScopeError


def test_geo_tenant_uow_enforces_read_write_and_bulk_boundaries(db: Session) -> None:
    default_tenant = db.exec(select(Tenant).where(Tenant.code == "default")).one()
    other_tenant = Tenant(code=f"geo-uow-{uuid.uuid4().hex[:12]}", name="GEO UoW tenant")
    db.add(other_tenant)
    db.flush()
    other_brand = GeoBrand(tenant_id=other_tenant.id, created_by=uuid.uuid4(), name="Other tenant brand")
    db.add(other_brand)
    db.commit()
    try:
        with Session(engine) as session:
            with GeoTenantUnitOfWork(session, default_tenant.id):
                assert session.exec(select(GeoBrand).where(GeoBrand.id == other_brand.id)).first() is None
                assert session.exec(text("SELECT current_setting('app.tenant_id', true)")).one()[0] == str(default_tenant.id)
                session.add(GeoBrand(tenant_id=other_tenant.id, created_by=uuid.uuid4(), name="Wrong tenant brand"))
                with pytest.raises(TenantScopeError, match="does not match"):
                    session.flush()
                session.rollback()
            with GeoTenantUnitOfWork(session, default_tenant.id):
                with pytest.raises(TenantScopeError, match="bulk DML"):
                    session.exec(delete(GeoBrand).where(GeoBrand.id == other_brand.id))
    finally:
        db.delete(other_brand)
        db.delete(other_tenant)
        db.commit()
