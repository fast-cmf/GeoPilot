"""Application use cases for tenant-owned monitoring prompts."""

import uuid

from app.modules.geo_monitoring.infrastructure.models import GeoPrompt
from app.modules.geo_monitoring.infrastructure.repository import GeoPromptRepository


class GeoPromptService:
    def __init__(self, repository: GeoPromptRepository) -> None:
        self.repository = repository

    def create_prompt(
        self, *, tenant_id: uuid.UUID, text: str, locale: str
    ) -> GeoPrompt:
        prompt = GeoPrompt(
            tenant_id=tenant_id,
            prompt_key=uuid.uuid4(),
            version=1,
            text=text,
            locale=locale,
            is_active=True,
        )
        return self.repository.add(prompt)

    def create_version(
        self,
        *,
        tenant_id: uuid.UUID,
        prompt_key: uuid.UUID,
        text: str,
        locale: str,
    ) -> GeoPrompt | None:
        self.repository.lock_prompt_key(
            tenant_id=tenant_id, prompt_key=prompt_key
        )
        versions = self.repository.get_versions_for_update(
            tenant_id=tenant_id, prompt_key=prompt_key
        )
        if not versions:
            return None

        latest = versions[-1]
        for version in versions:
            if version.is_active:
                version.is_active = False
                self.repository.save(version)

        new_version = GeoPrompt(
            tenant_id=tenant_id,
            prompt_key=prompt_key,
            version=latest.version + 1,
            text=text,
            locale=locale,
            is_active=True,
        )
        return self.repository.add(new_version)

    def deactivate(
        self, *, tenant_id: uuid.UUID, prompt_key: uuid.UUID
    ) -> bool:
        self.repository.lock_prompt_key(
            tenant_id=tenant_id, prompt_key=prompt_key
        )
        versions = self.repository.get_versions_for_update(
            tenant_id=tenant_id, prompt_key=prompt_key
        )
        if not versions:
            return False
        for version in versions:
            if version.is_active:
                version.is_active = False
                self.repository.save(version)
        return True
