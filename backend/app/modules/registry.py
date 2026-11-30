from collections.abc import Iterable

from fastapi import APIRouter

from app.modules.contracts import ModuleDefinition
from app.modules.geo_monitoring.module import definition as geo_monitoring_definition
from app.modules.platform import definition as platform_definition

MODULE_DEFINITIONS: dict[str, ModuleDefinition] = {
    platform_definition.code: platform_definition,
    geo_monitoring_definition.code: geo_monitoring_definition,
}


def get_module_definitions() -> dict[str, ModuleDefinition]:
    return MODULE_DEFINITIONS.copy()


def configure_tenant_owned_models(
    definitions: Iterable[ModuleDefinition],
) -> None:
    """Register tenant-owned ORM models from the enabled Edition composition."""
    from app.platform.public_api import register_tenant_owned_models

    register_tenant_owned_models(
        model
        for definition in definitions
        for model in definition.tenant_owned_models
    )


def get_module_routers(
    definitions: Iterable[ModuleDefinition],
) -> tuple[APIRouter, ...]:
    return tuple(router for definition in definitions for router in definition.routers)
