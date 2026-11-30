from collections.abc import Iterable
from typing import Any, Protocol, Self

from app.modules.contracts import TenantOwned


class TenantUnitOfWork(Protocol):
    """Stable context-manager contract for tenant-scoped module operations."""

    def __enter__(self) -> Self: ...

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None: ...


def register_tenant_owned_models(models: Iterable[type[TenantOwned]]) -> None:
    """Register enabled-module models with the Platform tenant-scope boundary.

    This is a composition-root operation. Business modules declare their models
    on ModuleDefinition; Platform never imports a business module implementation.
    """
    from app.platform.tenant_uow import register_tenant_owned_models as register

    register(models)
