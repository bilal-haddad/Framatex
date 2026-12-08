"""Doublons SHA-256 limités au Dossier Jaune de la commande, présentation selon les habilitations,
dépôts simultanés, et analyse des documents trompeurs (titre contredit par le contenu)."""
import json
import threading
import uuid

import fitz
from fastapi.testclient import TestClient

from app.main import app
from tests.test_document_reliability import technician
from tests.test_order_sheet import H, chef


def pdf(*lines):
    d = fitz.open(); d.new_page().insert_text((60, 80), "\n".join(lines), fontsize=12)
    return d.tobytes()


def unique(label='Pièce'):
    return pdf(f'{label} {uuid.uuid4().hex}', 'Contenu de test pour une commande fictive.')


def order(c, ref=None, name=None):
    ref = ref or f'CMD-{uuid.uuid4().hex[:8]}'
    r = c.post('/api/order-sheets', headers=H, json={'name': name or f'Commande {ref}', 'order_ref': ref})
    assert r.status_code in (200, 201), r.text
    return r.json()['id'], ref


def upload(c, lid, folder, name, data, doc_type='Autre'):
    r = c.post(f'/api/launches/{lid}/documents', headers=H, data={'folder': folder, 'title': name, 'doc_type': doc_type},
               files={'file': (name, data, 'application/pdf')})
    assert r.status_code == 201, r.text
    return r.json()


def stage(c, lid, folder, name, data):
    r = c.post(f'/api/launches/{lid}/document-uploads', headers=H, data={'folder': folder},
               files={'file': (name, data, 'application/pdf')})
    assert r.status_code == 201, r.text
    return r.json()


def publish(c, lid, staged, **body):
    payload = {'folder': 'jaune', 'doc_type': 'Autre', 'title': 'Pièce', 'confirm_type': True, **body}
    return c.post(f"/api/launches/{lid}/document-uploads/{staged['id']}/publish", headers=H, json=payload)


def exact(staged):
    return [item for item in staged['analysis']['relationships'] if item['kind'] == 'exact_duplicate']


def test_same_file_same_case_is_exact_and_never_a_silent_new_version():
    c = chef(); lid, _ = order(c)
    data = unique('BL')
    first = upload(c, lid, 'rose', 'BL-2027-001.pdf', data, 'Bon de livraison')
    staged = stage(c, lid, 'rose', 'BL-2027-001.pdf', data)
    [item] = exact(staged)
    assert item['access'] == 'full' and item['folder'] == 'rose' and item['folder_label'] == 'Rose'
    assert item['case'] == 'Bon de livraison' and item['original_name'] == 'BL-2027-001.pdf'
    assert item['candidate_version'] == 1 and item['candidate_document_id'] == first['id'] and item['uploaded_at']
    assert item['can_add_version'] is False                                        # jamais de version identique
    body = dict(folder='rose', doc_type='Bon de livraison', title='BL')
    r = publish(c, lid, staged, **body)
    assert r.status_code == 409 and 'Doublon exact' in r.json()['detail']
    for action in ('new_version', 'new_document'):
        r = publish(c, lid, staged, relationship_action=action, relationship_candidate_version_id=item['candidate_version_id'], **body)
        assert r.status_code == 422, (action, r.text)
    r = publish(c, lid, staged, relationship_action='keep_duplicate', relationship_reason='court', **body)
    assert r.status_code == 422                                                    # justification obligatoire
    r = publish(c, lid, staged, relationship_action='keep_duplicate', relationship_reason='Exemplaire signé conservé à part.',
                relationship_candidate_version_id=item['candidate_version_id'], **body)
    assert r.status_code == 201, r.text
    assert r.json()['id'] != first['id']
    # Nouvelle version strictement identique au document lui-même : refusée.
    again = c.post(f"/api/documents/{first['id']}/versions", headers=H, files={'file': ('copie.pdf', data, 'application/pdf')})
    assert again.status_code == 409


def test_renamed_other_case_other_folder_and_other_launch_of_the_same_order():
    c = chef(); lid, ref = order(c)
    data = unique()
    first = upload(c, lid, 'jaune', 'original.pdf', data, 'Fiche de prix')
    # Renommé, autre case du même sous-dossier.
    [renamed] = exact(stage(c, lid, 'jaune', 'renomme-totalement.pdf', data))
    assert renamed['candidate_document_id'] == first['id'] and renamed['case'] == 'Fiche de prix'
    # Autre sous-dossier de la même commande.
    [other_folder] = exact(stage(c, lid, 'vert', 'facture.pdf', data))
    assert other_folder['folder'] == 'jaune' and other_folder['same_launch'] is True
    # Autre lancement portant la même référence de commande.
    sibling, _ = order(c, ref=ref, name=f'Second lancement {ref}')
    [cross] = exact(stage(c, sibling, 'rose', 'x.pdf', data))
    assert cross['same_launch'] is False and cross['launch_id'] == lid and cross['folder'] == 'jaune'
    direct = upload(c, sibling, 'bleu', 'y.pdf', data)
    assert [m['document_id'] for m in direct['duplicates']] == [first['id']]
    groups = c.get(f'/api/launches/{sibling}/duplicates').json()
    [group] = [g for g in groups if g['documents'][0]['document_id'] == first['id']]
    assert {d['launch_id'] for d in group['documents']} == {lid, sibling}


def test_independent_orders_never_share_duplicates():
    c = chef()
    a, _ = order(c); b, _ = order(c)
    data = unique('Charte commune')
    upload(c, a, 'jaune', 'charte.pdf', data)
    assert exact(stage(c, b, 'jaune', 'charte.pdf', data)) == []
    assert upload(c, b, 'jaune', 'charte.pdf', data)['duplicates'] == []
    assert c.get(f'/api/launches/{b}/duplicates').json() == []
    # Lancements sans référence de commande : chacun est sa propre commande.
    x = c.post('/api/order-sheets', headers=H, json={'name': f'Sans ref {uuid.uuid4().hex[:6]}'}).json()['id']
    y = c.post('/api/order-sheets', headers=H, json={'name': f'Sans ref {uuid.uuid4().hex[:6]}'}).json()['id']
    upload(c, x, 'jaune', 'n.pdf', data)
    assert exact(stage(c, y, 'jaune', 'n.pdf', data)) == []


def test_restricted_technician_is_warned_without_any_confidential_detail():
    c = chef(); lid, _ = order(c)
    data = unique('Bon confidentiel')
    admin_doc = upload(c, lid, 'rose', 'BL-SECRET-77.pdf', data, 'Bon de livraison')
    t = technician(c, {lid: {'jaune': ['document.read', 'document.write']}})
    r = t.post(f'/api/launches/{lid}/document-uploads', headers=H, data={'folder': 'jaune'},
               files={'file': ('mon-fichier.pdf', data, 'application/pdf')})
    assert r.status_code == 201, r.text
    staged = r.json()
    [item] = exact(staged)
    assert item['access'] == 'restricted' and 'responsable habilité' in item['message']
    raw, related = json.dumps(staged), json.dumps(staged['analysis']['relationships'])
    for secret in (admin_doc['id'], 'BL-SECRET-77', admin_doc['latest']['id']):
        assert secret not in raw, secret
    for secret in ('Bon de livraison', 'rose', 'Rose', 'uploaded_at', 'candidate_version'):
        assert secret not in related, secret                                      # ni case, ni sous-dossier, ni version
    assert t.get(f"/api/documents/{admin_doc['id']}/versions/1/download").status_code in (403, 404)   # aucun téléchargement
    # Sans décision : refus ; justification : conservé, et l'administrateur voit la localisation exacte.
    r = t.post(f"/api/launches/{lid}/document-uploads/{staged['id']}/publish", headers=H,
               json={'folder': 'jaune', 'doc_type': 'Autre', 'title': 'Copie', 'confirm_type': True})
    assert r.status_code == 409
    r = t.post(f"/api/launches/{lid}/document-uploads/{staged['id']}/publish", headers=H,
               json={'folder': 'jaune', 'doc_type': 'Autre', 'title': 'Copie', 'confirm_type': True,
                     'relationship_action': 'keep_duplicate', 'relationship_reason': 'Copie nécessaire pour l’atelier.',
                     'relationship_candidate_version_id': item['candidate_ref']})
    assert r.status_code == 201, r.text
    [group] = c.get(f'/api/launches/{lid}/duplicates').json()
    assert {(d['folder'], d['title']) for d in group['documents']} == {('rose', 'BL-SECRET-77.pdf'), ('jaune', 'Copie')}
    # Consultation du Rose sans « Consulter les contrôles » : sous-dossier et case seulement.
    m = technician(c, {lid: {'jaune': ['document.read', 'document.write'], 'rose': ['document.read']}})
    staged = m.post(f'/api/launches/{lid}/document-uploads', headers=H, data={'folder': 'jaune'},
                    files={'file': ('autre.pdf', data, 'application/pdf')}).json()
    meta = next(item for item in exact(staged) if item.get('folder') == 'rose')
    assert meta['access'] == 'metadata' and meta['case'] == 'Bon de livraison'
    assert 'BL-SECRET-77' not in json.dumps(staged) and 'candidate_document_id' not in meta


def test_simultaneous_uploads_of_the_same_file_detect_each_other():
    c = chef(); lid, _ = order(c)
    data = unique('Simultané')
    staged = [stage(c, lid, 'jaune', f'copie-{n}.pdf', data) for n in range(2)]
    assert all(exact(item) == [] for item in staged)                              # rien d'existant au dépôt
    clients = [chef_client(c) for _ in staged]
    results, barrier = [], threading.Barrier(2)

    def go(client, item):
        barrier.wait()
        results.append(publish(client, lid, item, title=item['id']).status_code)

    threads = [threading.Thread(target=go, args=pair) for pair in zip(clients, staged)]
    for thread in threads: thread.start()
    for thread in threads: thread.join(60)
    assert sorted(results) == [201, 409], results


def chef_client(c):
    """Second client authentifié avec la même session (cookie) pour des requêtes parallèles."""
    other = TestClient(app)
    other.cookies.update(c.cookies)
    return other


def test_really_modified_file_is_a_new_version_not_an_exact_duplicate():
    c = chef(); lid, _ = order(c)
    base = 'Fiche de prix\nRéférence de commande : CMD-V-42\nPrix unitaire : 12,50 EUR / pièce'
    first = upload(c, lid, 'jaune', 'prix.pdf', pdf(*base.splitlines()), 'Fiche de prix')
    changed = pdf(*base.replace('12,50', '13,20').splitlines())
    staged = stage(c, lid, 'jaune', 'prix-v2.pdf', changed)
    assert exact(staged) == []
    kinds = {item['kind'] for item in staged['analysis']['relationships']}
    assert kinds <= {'new_version', 'potential_duplicate'} and kinds
    v2 = c.post(f"/api/documents/{first['id']}/versions", headers=H, files={'file': ('prix-v2.pdf', changed, 'application/pdf')})
    assert v2.status_code == 201 and v2.json()['latest']['number'] == 2


MISLEADING = ('FACTURE', 'Adresse de livraison : Atelier Nord, Casablanca', 'Date de livraison : 12/03/2027',
              'Transporteur : TransAtlas, vehicule 12-A-345', 'Quantite livree : 120 pieces',
              'Colis : 6 cartons, poids brut 48 kg', 'Signature du destinataire :')
EXPECTED = ("Le document est intitulé Facture, mais son contenu présente principalement des informations de livraison. "
            "Aucun montant ni aucune TVA n'ont été détectés. Le document pourrait correspondre à un bon de livraison. "
            "Vérification humaine requise.")


def _misleading(client, lid, folder):
    data = pdf(*MISLEADING, f'Ref {uuid.uuid4().hex}')
    r = client.post(f'/api/launches/{lid}/document-uploads', headers=H, data={'folder': folder},
                    files={'file': ('Facture.pdf', data, 'application/pdf')})
    assert r.status_code == 201, r.text
    staged = r.json()
    analysis = staged['analysis']
    assert analysis['coherence']['contradiction'] is True and analysis['coherence']['message'] == EXPECTED
    assert analysis['classification']['decisive'] is False                       # jamais de classement forcé
    codes = {item['code'] for item in analysis['verification']['findings']}
    assert 'title_content_contradiction' in codes and analysis['verification']['requires_human_review']
    # Dépôt sans confirmation : conservé « à vérifier », l'anomalie reste visible après le dépôt.
    decision = {'relationship_action': 'new_document'} if analysis['relationships'] else {}   # 2e dépôt : rapproché du 1er
    r = client.post(f"/api/launches/{lid}/document-uploads/{staged['id']}/publish", headers=H,
                    json={'folder': folder, 'doc_type': 'Facture', 'title': 'Facture déposée', **decision})
    assert r.status_code == 201, r.text
    assert r.json()['identification'] == 'to_verify'
    intake = client.get(f"/api/document-versions/{r.json()['latest']['id']}/intake").json()
    assert intake['identification']['status'] == 'to_verify'
    codes = {item['code'] for item in intake['verification']['findings']}
    assert {'title_content_contradiction'} <= codes
    return intake


def test_misleading_document_by_admin_and_by_technician():
    c = chef(); lid, _ = order(c)
    _misleading(c, lid, 'vert')
    t = technician(c, {lid: {'vert': ['document.read', 'document.write', 'controls.read']}})
    _misleading(t, lid, 'vert')
    # Une vraie facture n'est pas signalée.
    real = pdf('FACTURE N° F-2027-001', 'Prix unitaire : 12,50 EUR / piece', 'Montant total HT : 1500,00 EUR',
               'TVA 20 % : 300,00 EUR', 'Net a payer : 1800,00 EUR', f'Ref {uuid.uuid4().hex}')
    analysis = stage(c, lid, 'vert', 'Facture.pdf', real)['analysis']
    assert analysis['coherence']['contradiction'] is False and analysis['classification']['decisive'] is True
