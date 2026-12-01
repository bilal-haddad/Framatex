from types import SimpleNamespace

from app.document_search import _payload


def test_search_index_payload_removes_only_postgresql_forbidden_nul_bytes():
    version = SimpleNamespace(
        id='version-1',
        original_name='message\x00.eml',
        document=SimpleNamespace(title='Email logistique'),
    )
    analysis = {
        'comparison_text': 'contenu\x00identique',
        'fields': [
            {'key': 'reference_commande', 'value': 'CMD\x00042'},
            {'key': 'ignored', 'value': 'secret'},
        ],
    }

    payload = _payload(version, analysis)

    assert payload == {
        'version_id': 'version-1',
        'content': 'contenu identique',
        'title': 'Email logistique message .eml',
        'references': 'CMD 042',
    }
    assert all('\x00' not in value for key, value in payload.items() if key != 'version_id')
