"""Version 0.6 — QR paper bridge and version-specific integrity passport."""
import os
import re
import tempfile
from pathlib import Path

os.environ['FRAMATEX_DATA_DIR'] = tempfile.mkdtemp(prefix='framat-paper-')
os.environ['FRAMATEX_SECRET_KEY'] = 'paper-test-secret-key-' * 3
os.environ['FRAMATEX_PUBLIC_BASE_URL'] = 'http://127.0.0.1:8000'

import pytest
from fastapi.testclient import TestClient
from app.main import app, STORAGE
from app.core import Base, engine, SessionLocal, hash_password
from app.models import Role, RolePermission, User

H = {'X-Framatex-Request': '1'}

@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            admin=Role(name='Administrateur')
            observer=Role(name='Technicien restreint',grants=[RolePermission(action='launch.read'),
                    RolePermission(action='document.read',folder_slug='rose')])
            db.add_all([User(name='Admin',email='admin@paper.local',password_hash=hash_password('StrongPassword11!'),roles=[admin]),
                        User(name='Technicien restreint',email='reception@paper.local',password_hash=hash_password('StrongPassword11!'),roles=[observer])])
            db.commit()
        login(c, 'admin@paper.local')
        yield c
    Base.metadata.drop_all(engine)


def login(c,email):
    assert c.post('/api/auth/login',json={'email':email,'password':'StrongPassword11!'},headers=H).status_code==200


def launch(c):
    r=c.post('/api/launches',json={'name':'Lancement sans ORLI'},headers=H)
    assert r.status_code==201
    return r.json()['id']


def upload(c,lid,folder='jaune',name='fiche.txt',content=b'original'):
    r=c.post(f'/api/launches/{lid}/documents',data={'folder':folder,'title':'Fiche d emploi','doc_type':'Fiche d emploi'},files={'file':(name,content)},headers=H)
    assert r.status_code==201,r.text
    return r.json()


def test_qr_is_scannable_label_not_authentication(client, monkeypatch):
    lid=launch(client)
    result=client.get(f'/api/launches/{lid}/paper-link')
    assert result.status_code==200
    assert result.json()['url']==f'http://127.0.0.1:8000/espace-framatex#/passport/{lid}'
    assert result.json()['requires_authentication'] and not result.json()['is_access_token']
    pic=client.get(f'/api/launches/{lid}/paper-qr.png')
    assert pic.status_code==200 and pic.content.startswith(b'\x89PNG\r\n\x1a\n')
    assert pic.headers['cache-control']=='private, no-store'
    monkeypatch.setenv('FRAMATEX_PUBLIC_BASE_URL','https://framatex.local')
    label=client.get(f'/api/launches/{lid}/paper-label')
    # Étiquette : référence et nom de la commande, QR ; jamais l'identifiant interne ni l'URL.
    assert label.status_code==200 and 'Lancement sans ORLI' in label.text and lid not in label.text
    assert 'data:image/png;base64' in label.text
    client.post('/api/auth/logout',headers=H)
    assert client.get(f'/api/launches/{lid}/paper-qr.png').status_code==401
    assert client.get(f'/api/launches/{lid}/paper-label').status_code==401


def test_order_passport_is_fresh_and_requires_launch_access(client):
    lid=launch(client)
    response=client.get(f'/api/launches/{lid}/order-passport')
    assert response.status_code==200
    data=response.json()
    assert data['launch_id']==lid and data['sheet']['values']['name']=='Lancement sans ORLI'
    assert len(data['folders'])==4 and data['full_folder_url']==f'#/launch/{lid}'
    client.post('/api/auth/logout',headers=H)
    assert client.get(f'/api/launches/{lid}/order-passport').status_code==401


def test_qr_ignores_untrusted_request_host_and_checks_configuration(client,monkeypatch):
    lid=launch(client)
    r=client.get(f'/api/launches/{lid}/paper-link',headers={'host':'evil.invalid'})
    assert r.status_code==200 and 'evil.invalid' not in r.json()['url']
    monkeypatch.setenv('FRAMATEX_PUBLIC_BASE_URL','https://example.test/redirect?token=abc')
    assert client.get(f'/api/launches/{lid}/paper-link').status_code==503


def test_passport_detects_storage_tampering_and_old_versions(client):
    lid=launch(client)
    doc=upload(client,lid)
    ver=doc['latest']['id']
    passport=client.get(f'/api/document-versions/{ver}/passport')
    assert passport.status_code==200
    a=passport.json()
    assert a['version']==1 and a['is_current'] and a['integrity']['status']=='intact'
    assert len(a['sha256_registered'])==64
    assert a['uploader']['name']=='Admin'
    from app.models import DocumentVersion
    with SessionLocal() as db:
        path=STORAGE/db.get(DocumentVersion,ver).disk_name
    path.write_bytes(b'changed!')
    corrupt=client.get(f'/api/document-versions/{ver}/passport').json()
    assert corrupt['integrity']['status']=='mismatch'
    path.unlink()
    missing=client.get(f'/api/document-versions/{ver}/passport').json()
    assert missing['integrity']['status']=='missing'
    nextv=client.post(f'/api/documents/{doc["id"]}/versions',files={'file':('new.txt',b'v2')},headers=H)
    assert nextv.status_code==201
    latest=nextv.json()['latest']['id']
    fresh=client.get(f'/api/document-versions/{latest}/passport').json()
    assert fresh['is_current'] and fresh['previous_version']['id']==ver
    assert not client.get(f'/api/document-versions/{ver}/passport').json()['is_current']


def test_permission_filter_and_non_existing_passport(client):
    lid=launch(client)
    doc=upload(client,lid,'jaune')
    hidden=doc['latest']['id']
    rose=upload(client,lid,'rose')
    visible=rose['latest']['id']
    login(client,'reception@paper.local')
    assert client.get(f'/api/document-versions/{hidden}/passport').status_code==403
    assert client.get(f'/api/document-versions/{visible}/passport').status_code==200
    assert client.get('/api/document-versions/missing/passport').status_code==404
    assert client.get('/api/launches/non-existing/paper-qr.png').status_code==404


def test_qr_unusable_on_phone_is_reported_plainly_and_network_label_is_clean(client, monkeypatch):
    """Adresse du poste seul (127.0.0.1) : QR déclaré indisponible sur téléphone, sans détail technique
    (ni adresse, ni script, ni variable). Adresse du réseau privé : QR et étiquette propres, sans URL ni UUID,
    indépendamment de l'en-tête Host."""
    lid = launch(client)
    local = client.get(f'/api/launches/{lid}/paper-link').json()
    assert local['scope'] == 'local' and local['mobile_ready'] is False and 'warning' not in local
    label = client.get(f'/api/launches/{lid}/paper-label').text
    assert 'QR code indisponible sur téléphone' in label and 'base64' not in label
    for technical in ('127.0.0.1', 'FRAMATEX_', '.cmd', 'Adresse locale', 'recette', lid):
        assert technical not in label, technical
    monkeypatch.setenv('FRAMATEX_PUBLIC_BASE_URL', 'https://framatex.local')
    lan = client.get(f'/api/launches/{lid}/paper-link', headers={'host': 'evil.invalid'}).json()
    assert lan['scope'] == 'network' and lan['mobile_ready'] is True
    assert lan['url'] == f'https://framatex.local/espace-framatex#/passport/{lid}'
    label = client.get(f'/api/launches/{lid}/paper-label').text
    visible = re.sub(r'data:image/png;base64,[A-Za-z0-9+/=]+', '', label)
    assert 'base64' in label and 'passeport numérique' in label and 'http' not in visible and lid not in visible
    monkeypatch.setenv('FRAMATEX_PUBLIC_BASE_URL', 'http://192.168.1.20:8010')
    assert client.get(f'/api/launches/{lid}/paper-link').json()['url'].startswith('http://192.168.1.20:8010/')


def test_autonomous_passport_contains_selected_readable_fields_and_roundtrips(client):
    import io
    import zxingcpp
    from PIL import Image
    lid=launch(client)
    # Persist recognizable business data through the existing order-sheet API.
    saved=client.patch(f'/api/launches/{lid}/sheet',json={
        'name':'Commande Test QR','order_ref':'FT-QR-2026','client_name':'Atlas Textile',
        'orli_ref':'OR-778','article':'Veste modèle A','description':'Veste coton bleu',
        'quantity':120,'quantity_launched':60,'desired_date':'2026-12-20'
    },headers=H)
    assert saved.status_code==200,saved.text
    options=client.get(f'/api/launches/{lid}/autonomous-passport/options')
    assert options.status_code==200
    fields=[row['key'] for row in options.json()['fields'] if row['default'] and row['available']]
    qr=client.post(f'/api/launches/{lid}/autonomous-passport/qr.png',json={'fields':fields},headers=H)
    assert qr.status_code==200,qr.text
    decoded=zxingcpp.read_barcode(Image.open(io.BytesIO(qr.content)))
    assert decoded and decoded.text.startswith('FRAMATEX | PASSEPORT COMMANDE')
    for expected in ('FT-QR-2026','Atlas Textile','Veste modèle A','120'):
        assert expected in decoded.text
    assert 'http://' not in decoded.text and 'https://' not in decoded.text and '{' not in decoded.text
    # Explicitly omit a selected business field; the QR must reflect exactly the selection.
    small=client.post(f'/api/launches/{lid}/autonomous-passport/qr.png',json={'fields':['order_ref']},headers=H)
    small_decoded=zxingcpp.read_barcode(Image.open(io.BytesIO(small.content)))
    assert small_decoded and 'FT-QR-2026' in small_decoded.text and 'Atlas Textile' not in small_decoded.text
    pdf=client.post(f'/api/launches/{lid}/autonomous-passport.pdf',json={'fields':['order_ref','article']},headers=H)
    assert pdf.status_code==200 and pdf.content.startswith(b'%PDF-')


def test_autonomous_passport_never_silently_truncates_and_keeps_dynamic_qr(client):
    lid=launch(client)
    dynamic=client.get(f'/api/launches/{lid}/paper-qr.png')
    assert dynamic.status_code==200
    too_long='x'*1200
    from app.paper_routes import _passport_text
    with pytest.raises(Exception) as error:
        _passport_text({'name':too_long},['name'],'2026-12-08T00:00:00+00:00','r1')
    assert getattr(error.value,'status_code',None)==413


def test_saved_autonomous_passport_persists_refreshes_and_is_used_by_primary_flow(client):
    import io
    import zxingcpp
    from PIL import Image
    lid = launch(client)
    client.patch(f'/api/launches/{lid}/sheet', json={
        'order_ref': 'FT-PERSIST-01', 'client_name': 'Atlas Textile', 'article': 'Veste A', 'quantity': 42,
    }, headers=H)
    fields = ['order_ref', 'client_name', 'article', 'quantity']
    created = client.post(f'/api/launches/{lid}/autonomous-passport/qr.png', json={'fields': fields}, headers=H)
    assert created.status_code == 200, created.text
    first = client.get(f'/api/launches/{lid}/autonomous-passport/saved').json()
    assert first['saved'] and first['fields'] == fields and not first['stale']
    assert 'FT-PERSIST-01' in first['payload'] and 'Atlas Textile' in first['payload']
    saved_png = client.get(first['png_url'])
    assert saved_png.status_code == 200 and saved_png.content == created.content
    decoded = zxingcpp.read_barcode(Image.open(io.BytesIO(saved_png.content)))
    assert decoded and decoded.text == first['payload']
    # Stored artifacts remain available after a real session logout/login cycle.
    client.post('/api/auth/logout', headers=H)
    login(client, 'admin@paper.local')
    after_login = client.get(f'/api/launches/{lid}/autonomous-passport/saved').json()
    assert after_login['saved'] and after_login['payload'] == first['payload']
    assert client.get(after_login['pdf_url']).content.startswith(b'%PDF-')
    # Existing QR immediately reports stale after business data changes, without changing the QR itself.
    client.patch(f'/api/launches/{lid}/sheet', json={'article': 'Veste B'}, headers=H)
    stale = client.get(f'/api/launches/{lid}/autonomous-passport/saved').json()
    assert stale['saved'] and stale['stale'] and stale['payload'] == first['payload']
    refreshed = client.post(f'/api/launches/{lid}/autonomous-passport/qr.png', json={'fields': fields}, headers=H)
    assert refreshed.status_code == 200
    latest = client.get(f'/api/launches/{lid}/autonomous-passport/saved').json()
    assert not latest['stale'] and latest['payload'] != first['payload'] and 'Veste B' in latest['payload']


def test_saved_autonomous_passport_requires_auth_and_launch_access(client):
    lid = launch(client)
    assert client.get(f'/api/launches/{lid}/autonomous-passport/saved').json()['saved'] is False
    from app.models import Launch
    with SessionLocal() as db:
        db.get(Launch, lid).restricted = True
        db.commit()
    login(client, 'reception@paper.local')
    # A restricted launch remains inaccessible even when the user has launch.read.
    assert client.get(f'/api/launches/{lid}/autonomous-passport/saved').status_code in (403, 404)
    client.post('/api/auth/logout', headers=H)
    login(client, 'admin@paper.local')
    assert client.get(f'/api/launches/{lid}/autonomous-passport/saved').json()['saved'] is False
    assert client.get(f'/api/launches/{lid}/autonomous-passport/saved.png').status_code == 404
    client.post('/api/auth/logout', headers=H)
    assert client.get(f'/api/launches/{lid}/autonomous-passport/saved').status_code == 401


def test_readonly_technician_can_consult_saved_global_qr_but_cannot_change_it(client):
    from app.models import Launch, LaunchMember
    lid = launch(client)
    fields = ['order_ref', 'client_name']
    generated = client.post(f'/api/launches/{lid}/autonomous-passport/qr.png', json={'fields': fields}, headers=H)
    assert generated.status_code == 200
    with SessionLocal() as db:
        target = db.query(User).filter_by(email='reception@paper.local').one()
        admin = db.query(User).filter_by(email='admin@paper.local').one()
        db.get(Launch, lid).restricted = True
        db.add(LaunchMember(launch_id=lid, user_id=target.id, granted_by=admin.id))
        db.commit()
    client.post('/api/auth/logout', headers=H)
    login(client, 'reception@paper.local')
    saved = client.get(f'/api/launches/{lid}/autonomous-passport/saved')
    assert saved.status_code == 200 and saved.json()['saved'] and saved.json()['can_generate'] is False
    assert client.get(saved.json()['png_url']).status_code == 200
    assert client.get(saved.json()['pdf_url']).status_code == 200
    options = client.get(f'/api/launches/{lid}/autonomous-passport/options')
    assert options.status_code == 200 and options.json()['can_generate'] is False
    denied = client.post(f'/api/launches/{lid}/autonomous-passport/qr.png', json={'fields': ['order_ref']}, headers=H)
    assert denied.status_code == 403


def test_readonly_technician_without_saved_global_qr_gets_clear_empty_state(client):
    from app.models import Launch, LaunchMember
    lid = launch(client)
    with SessionLocal() as db:
        target = db.query(User).filter_by(email='reception@paper.local').one()
        admin = db.query(User).filter_by(email='admin@paper.local').one()
        db.get(Launch, lid).restricted = True
        db.add(LaunchMember(launch_id=lid, user_id=target.id, granted_by=admin.id))
        db.commit()
    client.post('/api/auth/logout', headers=H)
    login(client, 'reception@paper.local')
    response = client.get(f'/api/launches/{lid}/autonomous-passport/saved')
    assert response.status_code == 200
    assert response.json() == {'saved': False, 'launch_id': lid, 'can_generate': False}


def test_order_passport_is_never_cached_and_unknown_or_forbidden_is_explicit(client):
    """Le passeport est rechargé à chaque ouverture ; un UUID inconnu et un dossier interdit renvoient des
    statuts distincts que l'interface traduit en messages (404 introuvable, 403 non autorisé)."""
    lid = launch(client)
    response = client.get(f'/api/launches/{lid}/order-passport')
    assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
    assert client.get('/api/launches/00000000-0000-4000-8000-000000000000/order-passport').status_code == 404
    client.post('/api/auth/logout', headers=H)
    login(client, 'reception@paper.local')
    with SessionLocal() as db:
        from app.models import Launch
        restricted = db.get(Launch, lid)
        restricted.restricted = True
        db.commit()
    assert client.get(f'/api/launches/{lid}/order-passport').status_code in (403, 404)
