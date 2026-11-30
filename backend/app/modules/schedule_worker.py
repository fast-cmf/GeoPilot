"""Run module-owned tenant schedules outside HTTP processes."""

import argparse
import logging
import time

from sqlmodel import Session

from app.core.database import engine
from app.modules.access import get_runtime_manifest
from app.modules.registry import configure_tenant_owned_models, get_module_definitions
from app.platform.infra.module_tenant_directory import SqlEnabledModuleTenantDirectory
from app.platform.web_api import tenant_unit_of_work

logger = logging.getLogger(__name__)


def run_due_schedules(*, last_run: dict[str, float], now: float) -> int:
    """Run due handlers for tenants entitled to their owning module."""

    manifest = get_runtime_manifest()
    manifest_codes = {module.code for module in manifest.modules}
    completed = 0
    definitions = get_module_definitions()
    enabled_definitions = [definitions[code] for code in sorted(manifest_codes)]
    configure_tenant_owned_models(enabled_definitions)
    with Session(engine) as session:
        directory = SqlEnabledModuleTenantDirectory(session)
        for module_code in sorted(manifest_codes):
            definition = definitions[module_code]
            for schedule in definition.schedule_handlers:
                previous = last_run.get(schedule.code)
                if previous is not None and now - previous < schedule.interval_seconds:
                    continue
                tenant_ids = directory.list_enabled_tenant_ids(module_code=module_code)
                for tenant_id in tenant_ids:
                    with tenant_unit_of_work(session, tenant_id):
                        schedule.handler(session, tenant_id)
                    completed += 1
                last_run[schedule.code] = now
    return completed


def main() -> None:
    parser = argparse.ArgumentParser(description="Run module-owned tenant schedules")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--poll-seconds", type=float, default=30.0)
    args = parser.parse_args()
    last_run: dict[str, float] = {}
    while True:
        completed = run_due_schedules(last_run=last_run, now=time.monotonic())
        if args.once:
            return
        if completed == 0:
            time.sleep(max(1.0, args.poll_seconds))


if __name__ == "__main__":
    main()
