from alembic import context
from sqlalchemy import Column, MetaData, Table, Uuid, engine_from_config, pool

from app.core.config import settings
from app.modules.geo_monitoring.infrastructure.models import GEO_TENANT_MODELS

config = context.config
target_metadata = MetaData()
# External FK target only; Platform owns and migrates this table.
Table("tenant", target_metadata, Column("id", Uuid(), primary_key=True))
for model in GEO_TENANT_MODELS:
    model.__table__.to_metadata(target_metadata)


def include_name(name, type_, parent_names):
    if type_ == "schema":
        return name == "geo"
    if type_ == "table":
        return parent_names.get("schema_name") == "geo"
    return True


def include_object(obj, _name, type_, _reflected, _compare_to):
    if type_ == "table":
        return obj.schema == "geo"
    return True


def configure(**kwargs):
    context.configure(
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        include_object=include_object,
        compare_type=True,
        version_table="alembic_version_geo_monitoring",
        version_table_schema="public",
        **kwargs,
    )


def run_migrations_offline():
    configure(url=str(settings.SQLALCHEMY_DATABASE_URI), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = str(settings.SQLALCHEMY_DATABASE_URI)
    connectable = engine_from_config(
        configuration, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
