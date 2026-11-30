"""Stable module permission codes, with no implicit tenant grants."""

MODULE_CODE = "geo_monitoring"
PERMISSION_PREFIX = "geo.monitoring"

PROMPT_READ = f"{PERMISSION_PREFIX}:prompt:read"
PROMPT_WRITE = f"{PERMISSION_PREFIX}:prompt:write"
RUN_CREATE = f"{PERMISSION_PREFIX}:run:create"
RUN_READ = f"{PERMISSION_PREFIX}:run:read"
RUN_CANCEL = f"{PERMISSION_PREFIX}:run:cancel"

PERMISSIONS = (PROMPT_READ, PROMPT_WRITE, RUN_CREATE, RUN_READ, RUN_CANCEL)
