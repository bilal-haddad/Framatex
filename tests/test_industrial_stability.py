"""Corrections d'audit indépendantes de l'hébergement : surface exposée, outils de recette, QR."""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('FRAMATEX_DATA_DIR', tempfile.mkdtemp(prefix='framat-stability-'))
os.environ.setdefault('FRAMATEX_SECRET_KEY', 'stability-test-secret-key-' * 3)

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]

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


def test_backup_status_file_and_readiness_summary(admin, tmp_path):
    import importlib.util
    import json
    from app.main import DATA_DIR
    spec = importlib.util.spec_from_file_location('backup_framatex', 'scripts/backup_framatex.py')
    backup = importlib.util.module_from_spec(spec); spec.loader.exec_module(backup)
    assert backup.same_device(tmp_path, tmp_path) is True
    backup.write_status(DATA_DIR, tmp_path, {'status': 'ok', 'archive': 'framatex-backup-x.zip', 'same_disk': True})
    saved = json.loads((tmp_path / 'last-backup.json').read_text(encoding='utf-8'))
    assert saved['status'] == 'ok' and saved['finished_at'] and 'password' not in json.dumps(saved).lower()
    summary = admin.get('/api/health/ready').json()['checks']['last_backup']
    assert summary['status'] == 'ok' and summary['age_hours'] < 1 and summary['same_disk'] is True
    (DATA_DIR / 'last-backup.json').unlink()
    assert admin.get('/api/health/ready').json()['checks']['last_backup'] == {'status': 'aucune sauvegarde enregistrée'}


def test_backup_refuses_non_local_storage_and_scheduling_is_opt_in(monkeypatch, tmp_path):
    import subprocess
    import sys
    env = {**os.environ, 'FRAMATEX_STORAGE_BACKEND': 'supabase', 'DATABASE_URL': os.environ.get('DATABASE_URL', 'postgresql+psycopg://x@127.0.0.1/x')}
    run = subprocess.run([sys.executable, 'scripts/backup_framatex.py', 'backup', '--data-dir', str(tmp_path), '--dest', str(tmp_path / 'b')],
                         env=env, capture_output=True, text=True)
    assert run.returncode != 0 and 'stockage local' in run.stderr and not (tmp_path / 'b').exists()
    schedule = open('scripts/schedule_backup_windows.ps1', encoding='utf-8-sig').read()
    # Désactivée par défaut : sans -Enable, le script ne fait qu'afficher l'état.
    assert "if (-not $Enable) {" in schedule and schedule.index('if (-not $Enable)') < schedule.index('Register-ScheduledTask')
    assert '-LogonType Interactive' in schedule and 'Password' not in schedule      # aucun mot de passe stocké
    assert 'Unregister-ScheduledTask' in schedule and 'backup_postgresql_windows.ps1' in schedule
    assert 'même disque' in schedule


def test_local_name_is_optional_validated_and_private_only():
    sys.path.insert(0, str(ROOT / 'scripts'))
    import local_name
    assert local_name.normalize('FRAMATEX.local') == 'framatex'
    for bad in ('', 'framatex_pc', '-x', 'a' * 41, 'fx.example'):
        with pytest.raises(ValueError):
            local_name.normalize(bad)
    assert local_name.private_ipv4('192.168.1.20') == '192.168.1.20'
    for bad in ('8.8.8.8', '127.0.0.1', '::1'):
        with pytest.raises(ValueError):
            local_name.private_ipv4(bad)
    messages = []
    assert local_name.start_from_env({}, '192.168.1.20', 8000, messages.append) is None   # désactivé par défaut
    assert local_name.start_from_env({'FRAMATEX_LOCAL_NAME': 'bad_name'}, '192.168.1.20', 8000, messages.append) is None
    assert len(messages) == 1 and 'ignoré' in messages[0]
    assert local_name.start_from_env({'FRAMATEX_LOCAL_NAME': 'framatex'}, '8.8.8.8', 8000, messages.append) is None
    mobile = (ROOT / 'scripts' / 'start_mobile_test.ps1').read_text(encoding='utf-8-sig')
    assert "[string]$LocalName = ''" in mobile and "'FRAMATEX_LOCAL_NAME') {" in mobile   # restauré après la recette
    runtime = (ROOT / 'scripts' / 'windows_runtime.py').read_text(encoding='utf-8')
    assert 'start_from_env' in runtime and 'local_name_handle.close()' in runtime
