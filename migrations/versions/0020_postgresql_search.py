"""Recherche plein texte PostgreSQL (remplace l'index FTS5 de SQLite)

Révision : 0020
Précédente : 0019

- unaccent (fonction enveloppe IMMUTABLE, indexable) : recherche insensible aux accents ;
- pg_trgm : disponible pour des recherches approchées ultérieures ;
- table document_search_index : texte analysé (OCR compris), titre et références métier de chaque
  version, vecteur tsvector généré (configuration « simple » : codes et références non racinisés)
  et index GIN. Les droits sont appliqués par l'application avant toute restitution.
"""
from alembic import op
import sqlalchemy as sa

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    quote = bind.dialect.identifier_preparer.quote

    def ensure_extension(name: str) -> str:
        """Install new extensions in public, but preserve existing placements.

        A private FRAMATEX schema is deliberately first in ``search_path``.  A
        bare ``CREATE EXTENSION`` therefore installs into that schema on a new
        database, while the extension's dictionary/function was historically
        referenced as ``public.unaccent``.  New installations are explicit;
        existing installations are discovered from the catalog so upgrades do
        not move or invalidate user-owned extension objects.
        """
        schema = bind.execute(sa.text(
            "SELECT n.nspname FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = :name"
        ), {"name": name}).scalar()
        if schema:
            return str(schema)
        bind.exec_driver_sql(f"CREATE EXTENSION IF NOT EXISTS {name} WITH SCHEMA public")
        schema = bind.execute(sa.text(
            "SELECT n.nspname FROM pg_extension e "
            "JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = :name"
        ), {"name": name}).scalar()
        if not schema:
            raise RuntimeError(f"Extension PostgreSQL {name!r} introuvable après installation")
        return str(schema)

    unaccent_schema = ensure_extension("unaccent")
    ensure_extension("pg_trgm")
    function_schema = bind.execute(sa.text("SELECT current_schema()")).scalar() or "public"
    # Qualify both the function and its regdictionary.  This remains valid if
    # an existing installation placed unaccent outside public, and the fixed
    # search_path is retained while evaluating the immutable wrapper.
    dictionary_name = f"{unaccent_schema}.unaccent".replace("'", "''")
    bind.exec_driver_sql(f"""CREATE OR REPLACE FUNCTION {quote(function_schema)}.framatex_unaccent(text)
                  RETURNS text LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
                  SET search_path = {quote(unaccent_schema)}, pg_catalog
                  AS $framatex_unaccent$ SELECT {quote(unaccent_schema)}.unaccent(
                       '{dictionary_name}'::regdictionary, $1) $framatex_unaccent$""")
    op.create_table(
        'document_search_index',
        # Sans clé étrangère, comme l'index FTS5 SQLite : index dérivé, reconstruisible, purgé explicitement ;
        # les résultats sont toujours rejoints aux versions actives et autorisées.
        sa.Column('version_id', sa.String(36), primary_key=True),
        sa.Column('content', sa.Text(), nullable=False, server_default=''),
        sa.Column('title', sa.Text(), nullable=False, server_default=''),
        sa.Column('references', sa.Text(), nullable=False, server_default=''),
    )
    op.execute("""ALTER TABLE document_search_index ADD COLUMN search_vector tsvector
                  GENERATED ALWAYS AS (to_tsvector('simple', framatex_unaccent(lower(
                      title || ' ' || "references" || ' ' || content)))) STORED""")
    op.execute("CREATE INDEX ix_document_search_index_vector ON document_search_index USING gin (search_vector)")


def downgrade():
    op.drop_table('document_search_index')
    op.execute("DROP FUNCTION IF EXISTS framatex_unaccent(text)")
