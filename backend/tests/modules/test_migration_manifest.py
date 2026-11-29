from pathlib import Path
from unittest.mock import Mock

import pytest

from app.modules import migrations
from app.modules.manifest import BuildManifest


def test_migration_manifest_uses_packaged_artifact(monkeypatch, tmp_path: Path) -> None:
    path = tmp_path / "build-manifest.json"
    manifest = BuildManifest(
        edition="base",
        source_revision="a" * 40,
        platform_version="1.0.0",
        manifest_digest="sha256:test",
    )
    loader = Mock(return_value=manifest)
    builder = Mock(side_effect=AssertionError("must not require a Git checkout"))
    monkeypatch.setattr(migrations.settings, "BUILD_MANIFEST_PATH", path)
    monkeypatch.setattr(migrations, "load_manifest_file", loader)
    monkeypatch.setattr(migrations, "build_manifest", builder)

    assert migrations.migration_manifest(edition="base") is manifest
    loader.assert_called_once_with(path)
    builder.assert_not_called()

    with pytest.raises(ValueError, match="does not match build manifest"):
        migrations.migration_manifest(edition="suite")


def test_migration_manifest_builds_from_source_without_artifact(monkeypatch) -> None:
    builder = Mock()
    monkeypatch.setattr(migrations.settings, "BUILD_MANIFEST_PATH", None)
    monkeypatch.setattr(migrations, "build_manifest", builder)

    assert migrations.migration_manifest(edition="suite") is builder.return_value
    builder.assert_called_once_with(edition="suite")
