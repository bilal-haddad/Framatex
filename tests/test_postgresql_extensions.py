"""Garanties PostgreSQL des extensions de recherche et du wrapper accents."""

from sqlalchemy import text

from app.core import engine


def test_search_extensions_and_unaccent_wrapper_are_available():
    with engine.connect() as connection:
        rows = connection.execute(text(
            "SELECT e.extname, n.nspname "
            "FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname IN ('unaccent', 'pg_trgm')"
        )).all()
        schemas = {name: schema for name, schema in rows}
        assert set(schemas) == {"unaccent", "pg_trgm"}
        assert all(schema for schema in schemas.values())
        assert connection.scalar(text("SELECT framatex_unaccent('Été à Casablanca')")) == "Ete a Casablanca"
        assert connection.scalar(text(
            "SELECT EXISTS (SELECT 1 FROM pg_ts_dict d "
            "JOIN pg_namespace n ON n.oid = d.dictnamespace "
            "WHERE n.nspname = :schema AND d.dictname = 'unaccent')"
        ), {"schema": schemas["unaccent"]})

