"""Corrections d'audit indépendantes de l'hébergement : surface exposée, outils de recette, QR."""
import os
import tempfile

os.environ.setdefault('FRAMATEX_DATA_DIR', tempfile.mkdtemp(prefix='framat-stability-'))
os.environ.setdefault('FRAMATEX_SECRET_KEY', 'stability-test-secret-key-' * 3)

import pytest
from fastapi.testclient import TestClient

from app.core import Base, SessionLocal, engine, hash_password
from app.main import app
from app.models import Role, User

H = {'X-Framatex-Request': '1'}
PASSWORD = 'StrongPassword11!'


@pytest.fixture
def admin():
    Base.metadata.drop_all(engine)
    with TestClient(app) as client:
        with SessionLocal() as db:
            db.add(User(name='Admin', email='admin@stability.local', password_hash=hash_password(PASSWORD),
                        roles=[Role(name='Administrateur')]))
            db.commit()
        assert client.post('/api/auth/login', json={'email': 'admin@stability.local', 'password': PASSWORD},
                           headers=H).status_code == 200
        yield client
    Base.metadata.drop_all(engine)


def test_api_documentation_is_closed_by_default(admin):
    # /docs, /redoc et /openapi.json exposaient les 154 routes à tout le réseau local.
    for path in ('/docs', '/redoc', '/openapi.json'):
        assert admin.get(path).status_code == 404, path


def test_readiness_details_are_reserved_to_the_server_host(admin):
    local = admin.get('/api/health/ready').json()
    assert 'checks' in local and local['checks']['database'] == 'ok'
    with TestClient(app, client=('192.168.1.30', 52000)) as lan:
        remote = lan.get('/api/health/ready')
    assert remote.status_code == 200 and remote.json() == {'status': 'ready'}


def test_pilot_feedback_tool_hidden_unless_explicitly_enabled(admin, monkeypatch):
    assert admin.get('/api/auth/me').json()['features'] == {'pilot_feedback': False}
    monkeypatch.setenv('FRAMATEX_PILOT_FEEDBACK', '1')
    assert admin.get('/api/auth/me').json()['features'] == {'pilot_feedback': True}
    source = open('static/app.js', encoding='utf-8').read()
    assert "state.me.features?.pilot_feedback?[['pilot','clipboard','Recette pilote']]:[]" in source


def test_history_module_is_loaded_last_and_never_grants_access():
    html = open('static/index.html', encoding='utf-8').read()
    assert html.index('history-navigation.js') > html.index('trash.js') > html.index('app.js')
    module = open('static/history-navigation.js', encoding='utf-8').read()
    # Le module ne fait que rejouer les écrans existants : aucun appel d'API ni décision de droit.
    assert 'api(' not in module and 'fetch(' not in module
