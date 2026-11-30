"""Verify the three supported PostgreSQL upgrade paths in disposable schemas.

Usage (test database only)::

    FRAMATEX_RECETTE_DATABASE_URL=postgresql+psycopg://.../framatex_test \
        python scripts/verify_final_migration_paths.py

The script never touches the default/public schema.  It creates random schemas
whose names start with ``framatex_final_migration_`` and removes only those
schemas after all assertions have completed.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import uuid
from urllib.parse import urlparse

import psycopg


PREFIX = "framatex_final_migration_"


def _alembic(target: str) -> None:
    from alembic import command
    from app.core import engine
    from app.migrate import _alembic_config

    config = _alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, target)


def _stamp(target: str) -> None:
    from alembic import command
    from app.core import engine
    from app.migrate import _alembic_config

    config = _alembic_config()
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.stamp(config, target, purge=True)


def child(scenario: str) -> None:
    import app.all_models  # noqa: F401
    from app.core import Base, SessionLocal, engine
    from app.migrate import migrate, postgresql_heads
    from app.models import Role

    if scenario == "fresh":
        migrate()
    elif scenario == "bilal-0023":
        _alembic("0023")
    elif scenario == "rudolf-0023":
        # Rudolf's 0023 contained the OCR index and preventive-memory columns.
        # Reproduce that structure, then retain its already-recorded 0023 ID.
        _alembic("0020")
        Base.metadata.create_all(engine, checkfirst=True)
        _stamp("0023")
    else:
        raise AssertionError(scenario)

    sentinel = f"Migration sentinel {scenario}"
    with SessionLocal() as db:
        db.add(Role(name=sentinel))
        db.commit()
    migrate()
    migrate()  # idempotence and restart path
    assert postgresql_heads() == ("0024", "0024")
    with SessionLocal() as db:
        assert db.query(Role).filter(Role.name == sentinel).count() == 1
    print(f"{scenario}: 0024, sentinel preserved")


def parent() -> None:
    raw = (os.getenv("FRAMATEX_RECETTE_DATABASE_URL") or os.getenv("DATABASE_URL") or "").strip()
    if not raw.startswith(("postgresql", "postgres")):
        raise SystemExit("FRAMATEX_RECETTE_DATABASE_URL PostgreSQL est obligatoire")
    parsed = urlparse(raw.replace("postgresql+psycopg://", "postgresql://", 1))
    database = parsed.path.lstrip("/")
    if not re.search(r"(?:test|recette|ci)", database, re.I):
        raise SystemExit("Refus : le nom de la base doit contenir test, recette ou ci")
    connect_url = raw.replace("postgresql+psycopg://", "postgresql://", 1)
    schemas = [PREFIX + uuid.uuid4().hex[:12] for _ in range(3)]
    try:
        with psycopg.connect(connect_url, autocommit=True) as connection:
            for schema in schemas:
                connection.execute(f'CREATE SCHEMA "{schema}"')
        for scenario, schema in zip(("fresh", "bilal-0023", "rudolf-0023"), schemas):
            env = {**os.environ, "DATABASE_URL": raw, "FRAMATEX_DB_SCHEMA": schema,
                   "FRAMATEX_SECRET_KEY": "migration-recipe-secret-" * 3,
                   "PYTHONPATH": os.getcwd()}
            subprocess.run([sys.executable, __file__, "--scenario", scenario], env=env, check=True)
    finally:
        with psycopg.connect(connect_url, autocommit=True) as connection:
            for schema in schemas:
                if schema.startswith(PREFIX):
                    connection.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=("fresh", "bilal-0023", "rudolf-0023"))
    args = parser.parse_args()
    child(args.scenario) if args.scenario else parent()
