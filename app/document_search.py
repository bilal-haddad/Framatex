"""Index plein texte local du contenu documentaire déjà analysé (OCR compris).

SQLite : table virtuelle FTS5 `document_content_fts` (migrateur historique).
PostgreSQL : table `document_search_index` (tsvector généré, index GIN, insensible aux accents via
`framatex_unaccent`, révision Alembic 0020) ; recherche par préfixe de chaque mot.
Dans les deux cas, la fonction ne renvoie que des identifiants de versions : les droits (commande,
sous-dossier, éléments supprimés) sont appliqués par l'appelant avant toute restitution.
"""
from __future__ import annotations

import re

from .intake import MAX_TEXT

from sqlalchemy import bindparam, text

TOKENS = re.compile(r'[\wÀ-ÿ]{2,}', flags=re.UNICODE)


def _safe_database_text(value) -> str:
    """Return text accepted by PostgreSQL without altering duplicate fingerprints.

    Extractors can legitimately encounter NUL bytes in malformed/binary message
    bodies. PostgreSQL text columns reject those bytes, so strip only NUL at the
    search-index boundary. The original file and its SHA-256 remain untouched.
    """
    return str(value or '').replace('\x00', ' ')


def _postgres(db) -> bool:
    return db.get_bind().dialect.name == 'postgresql'


def _payload(version, analysis):
    content = _safe_database_text(
        analysis.get('extracted_text') or analysis.get('comparison_text') or analysis.get('text_excerpt') or ''
    ).strip()[:MAX_TEXT]
    references = ' '.join(str(field.get('value', '')) for field in analysis.get('fields', [])
                          if field.get('key', '').startswith('reference_') or field.get('key') == 'numero_lancement')
    return {'version_id': version.id, 'content': content,
            'title': _safe_database_text(f'{version.document.title} {version.original_name}'),
            'references': _safe_database_text(references)}


def index_document_version(db, version, analysis: dict | None):
    if not analysis:
        return
    values = _payload(version, analysis)
    if _postgres(db):
        db.execute(text('INSERT INTO document_search_index (version_id, content, title, "references") '
                        'VALUES (:version_id, :content, :title, :references) '
                        'ON CONFLICT (version_id) DO UPDATE SET content = EXCLUDED.content, title = EXCLUDED.title, '
                        '"references" = EXCLUDED."references"'), values)
        return
    db.execute(text('DELETE FROM document_content_fts WHERE version_id = :version_id'), {'version_id': version.id})
    db.execute(text('INSERT INTO document_content_fts(version_id, content, title, "references") '
                    'VALUES (:version_id, :content, :title, :references)'), values)


def remove_version(db, version_id: str):
    table = 'document_search_index' if _postgres(db) else 'document_content_fts'
    db.execute(text(f'DELETE FROM {table} WHERE version_id = :v'), {'v': version_id})


def search_content(db, query: str, limit: int = 500) -> dict[str, str]:
    tokens = TOKENS.findall(query)[:12]
    if not tokens:
        return {}
    if _postgres(db):
        # Mots saisis (caractères de mot uniquement : aucune syntaxe tsquery injectable), chacun en préfixe.
        expression = ' & '.join(f'{token.lower()}:*' for token in tokens)
        rows = db.execute(text('''SELECT version_id,
            ts_headline('simple', content, to_tsquery('simple', framatex_unaccent(:query)),
                        'StartSel=[, StopSel=], MaxWords=18, MinWords=6, MaxFragments=1, FragmentDelimiter=" … "') AS excerpt
            FROM document_search_index WHERE search_vector @@ to_tsquery('simple', framatex_unaccent(:query))
            LIMIT :limit'''), {'query': expression, 'limit': limit}).all()
        return {version_id: excerpt for version_id, excerpt in rows}
    expression = ' AND '.join('"' + token.replace('"', '""') + '"*' for token in tokens)   # préfixes, comme PostgreSQL
    rows = db.execute(text('''SELECT version_id,
        snippet(document_content_fts, 1, '[', ']', ' … ', 18) AS excerpt
        FROM document_content_fts WHERE document_content_fts MATCH :query LIMIT :limit'''),
        {'query': expression, 'limit': limit}).all()
    return {version_id: excerpt for version_id, excerpt in rows}


def search_visible_versions(db, folder_ids: list[str], terms: list[str], limit: int = 5, *,
                            history: bool = False, semantic=None):
    """Rank only authorized versions and return a page/version citation."""
    if not folder_ids or not _postgres(db):
        return []
    tokens = TOKENS.findall(" ".join(terms))[:8]
    query = " | ".join(f"{token.lower()}:*" for token in tokens)
    parameters = {"folder_ids": folder_ids, "query": query, "all_terms": query.replace(" | ", " & "),
                  "history": history, "limit": limit}
    distance = "NULL::double precision"
    use_semantic = False
    if semantic and tokens:
        schema = db.execute(text("""
            SELECT quote_ident(n.nspname) FROM pg_extension e
            JOIN pg_namespace n ON n.oid = e.extnamespace
            WHERE e.extname = 'vector' AND has_schema_privilege(n.oid, 'USAGE')
        """)).scalar_one_or_none()
        if schema:
            use_semantic = True
            model, vector = semantic
            parameters.update(model=model, dimensions=len(vector), embedding=vector)
            distance = f"""CASE WHEN p.embedding_model = :model
                                AND cardinality(p.embedding) = :dimensions THEN
                {schema}.cosine_distance(CAST(p.embedding AS {schema}.vector),
                                        CAST(CAST(:embedding AS real[]) AS {schema}.vector))
                END"""
    statement = text(f"""
        WITH search AS (
            SELECT to_tsquery('simple', framatex_unaccent(:query)) AS terms,
                   to_tsquery('simple', framatex_unaccent(:all_terms)) AS all_terms
        ), visible AS MATERIALIZED (
            SELECT d.id AS document_id, d.title, d.doc_type, l.id AS launch_id, l.order_ref,
                   f.slug AS folder, v.id AS version_id, v.number AS version, v.original_name,
                   v.number = latest_version.number AS is_current, v.created_at
            FROM folders f
            JOIN launches l ON l.id = f.launch_id
            JOIN documents d ON d.folder_id = f.id AND d.deleted_at IS NULL
            JOIN document_versions v ON v.document_id = d.id AND v.deleted_at IS NULL
            CROSS JOIN LATERAL (
                SELECT max(latest.number) AS number FROM document_versions latest
                WHERE latest.document_id = d.id AND latest.deleted_at IS NULL
            ) latest_version
            WHERE f.id IN :folder_ids AND (:history OR v.number = latest_version.number)
        )
        SELECT v.*, p.location,
               CASE WHEN p.lexical THEN
                   ts_headline('simple', p.content, search.terms,
                               'StartSel=[, StopSel=], MaxWords=25, MinWords=6, MaxFragments=1')
               WHEN p.content IS NOT NULL THEN left(p.content, 350)
               WHEN i.search_vector @@ search.terms THEN
                   ts_headline('simple', i.content, search.terms,
                               'StartSel=[, StopSel=], MaxWords=25, MinWords=6, MaxFragments=1')
               END AS excerpt
        FROM visible v
        LEFT JOIN document_search_index i ON i.version_id = v.version_id
        CROSS JOIN search
        CROSS JOIN LATERAL (
            SELECT to_tsvector('simple', framatex_unaccent(concat_ws(' ', v.title, v.doc_type,
                                                                      v.original_name))) AS vector
        ) metadata
        LEFT JOIN LATERAL (
            SELECT p.content, p.location, ranks.lexical, ranks.distance, ranks.score
            FROM document_passages p
            CROSS JOIN LATERAL (
                SELECT to_tsvector('simple', framatex_unaccent(p.content)) AS vector, {distance} AS distance
            ) candidate
            CROSS JOIN LATERAL (
                SELECT candidate.vector @@ search.terms AS lexical,
                       ts_rank(candidate.vector, search.terms) AS score, candidate.distance
            ) ranks
            WHERE p.version_id = v.version_id AND :query <> ''
              AND (i.search_vector @@ search.terms OR {str(use_semantic).lower()})
              AND (ranks.lexical OR ranks.distance <= 0.40)
            ORDER BY (candidate.vector @@ search.all_terms) DESC, ranks.lexical DESC,
                     ranks.score DESC, ranks.distance NULLS LAST, p.position
            LIMIT 1
        ) p ON true
        WHERE :query = '' OR i.search_vector @@ search.terms OR metadata.vector @@ search.terms
                           OR p.content IS NOT NULL
        ORDER BY COALESCE(metadata.vector @@ search.all_terms, false) DESC,
                 COALESCE(p.lexical AND i.search_vector @@ search.all_terms, false) DESC,
                 COALESCE(metadata.vector @@ search.terms, false) DESC,
                 COALESCE(i.search_vector @@ search.all_terms, false) DESC,
                 COALESCE(p.lexical, false) DESC, p.score DESC NULLS LAST,
                 ts_rank(i.search_vector, search.terms) DESC NULLS LAST, p.distance NULLS LAST,
                 v.created_at DESC, v.version_id
        LIMIT :limit
    """).bindparams(bindparam("folder_ids", expanding=True))
    return db.execute(statement, parameters).mappings().all()


def enqueue_document_version(db, version_id: str):
    if _postgres(db):
        db.execute(text("""
            INSERT INTO document_index_jobs (version_id) VALUES (:version_id) ON CONFLICT DO NOTHING
        """), {"version_id": version_id})
