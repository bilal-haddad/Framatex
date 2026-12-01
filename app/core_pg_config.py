"""Configuration PostgreSQL/preview sans déplacer implicitement les données locales."""
from __future__ import annotations

import os
import re
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool


_IDENT = re.compile(r'^[a-z][a-z0-9_]{0,62}$')


def data_dir(root: Path) -> Path:
    configured = os.getenv('FRAMATEX_DATA_DIR')
    if os.getenv('VERCEL'):
        # Vercel application source (/var/task) is read-only. /tmp is volatile.
        result = Path(configured if configured else '/tmp/framatex').resolve()
        if not result.is_relative_to('/tmp'):
            raise RuntimeError('Sur Vercel, FRAMATEX_DATA_DIR doit se trouver sous /tmp')
        return result
    return Path(configured if configured else str(root / 'data')).resolve()


def database_configuration(root: Path, data: Path):
    url_str = os.getenv('DATABASE_URL', '').strip()
    if not url_str:
        if os.getenv('VERCEL'):
            raise RuntimeError('DATABASE_URL persistent est obligatoire sur Vercel; SQLite /tmp est interdit')
        raise RuntimeError("DATABASE_URL PostgreSQL est absente. Aucun repli SQLite n'est effectué.")
    url = make_url(url_str)
    if url.get_backend_name() == 'sqlite':
        if os.getenv('VERCEL'):
            raise RuntimeError('SQLite persistant est impossible sur Vercel : configurer PostgreSQL')
        if os.getenv('FRAMATEX_LEGACY_SQLITE_MODE') != '1':
            raise RuntimeError("SQLite est réservé aux outils historiques de migration.")
        return url_str, {'connect_args': {'check_same_thread': False, 'timeout': 15}}, None
    if url.get_backend_name() != 'postgresql':
        raise RuntimeError('SGBD inconnu : utiliser SQLite local ou PostgreSQL')
    schema = (os.getenv('FRAMATEX_DB_SCHEMA') or os.getenv('FRAMATEX_BILAL_DB_SCHEMA') or '').strip() or None
    if os.getenv('VERCEL') and not schema:
        raise RuntimeError('FRAMATEX_DB_SCHEMA privé est obligatoire sur Vercel')
    if schema and (not _IDENT.fullmatch(schema) or schema in ('public', 'auth', 'storage', 'pg_catalog')):
        raise RuntimeError('FRAMATEX_DB_SCHEMA doit être un schéma privé dédié, non public')
    if url.drivername != 'postgresql+psycopg':
        url_str = url.set(drivername='postgresql+psycopg').render_as_string(hide_password=False)
    options = (f"-c timezone=UTC -c statement_timeout={int(os.getenv('FRAMATEX_PG_STATEMENT_TIMEOUT_MS', '30000'))}"
               f" -c lock_timeout={int(os.getenv('FRAMATEX_PG_LOCK_TIMEOUT_MS', '10000'))}"
               f" -c idle_in_transaction_session_timeout={int(os.getenv('FRAMATEX_PG_IDLE_TX_TIMEOUT_MS', '60000'))}")
    kwargs = {'pool_pre_ping': True, 'connect_args': {
        'connect_timeout': 10, 'prepare_threshold': None,
        'sslmode': 'require' if os.getenv('VERCEL') else url.query.get('sslmode', 'prefer'),
        'options': options, 'application_name': 'framatex'},
        'pool_timeout': int(os.getenv('FRAMATEX_DB_POOL_TIMEOUT', '30'))}
    if os.getenv('VERCEL'):
        kwargs.pop('pool_timeout', None)
        kwargs['poolclass'] = NullPool
    else:
        kwargs.update(pool_size=int(os.getenv('FRAMATEX_DB_POOL_SIZE', '10')),
                      max_overflow=int(os.getenv('FRAMATEX_DB_MAX_OVERFLOW', '10')), pool_recycle=1800)
    if schema:
        kwargs['execution_options'] = {'schema_translate_map': {None: schema}}
    return url_str, kwargs, schema


def install_postgresql_search_path(engine, schema: str) -> None:
    """Pin every transaction to the private schema, including raw SQL text().

    SQLAlchemy's schema_translate_map only affects compiled Table objects.
    Most existing Framatex queries use unqualified SQL text; without this
    hook they would otherwise resolve against Supabase's historical public
    schema. SET LOCAL is transaction-scoped and safe with a transaction pooler.
    """
    if not schema or not _IDENT.fullmatch(schema) or schema in ('public', 'auth', 'storage', 'pg_catalog'):
        raise RuntimeError('Schéma PostgreSQL privé invalide')

    @event.listens_for(engine, 'begin')
    def _select_schema(connection):
        # schema is restricted to a-z, 0-9 and _ before interpolation.
        # ``public`` reste après le schéma privé pour rendre accessibles les
        # opérateurs d'extensions PostgreSQL (pg_trgm/vector) sans permettre à
        # une table publique de masquer une table FRAMATEX.
        connection.exec_driver_sql(f'SET LOCAL search_path TO "{schema}", public, pg_catalog')
