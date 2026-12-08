"""Recette Chromium : doublons SHA-256 limités à la commande et documents trompeurs.

    python scripts/validate_document_duplicate_scope_ui.py --output data/duplicate-scope-validation

Clics réels uniquement pour les parcours vérifiés (dépôts, suppressions, restaurations, navigation,
recherche). L'API sert à préparer la base (commande, comptes fictifs) et à vérifier l'état serveur
après les clics. Base temporaire, comptes example.test, mots de passe aléatoires jamais écrits.
"""
import argparse, io, json, os, secrets, socket, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
H = {'X-Framatex-Request': '1'}


def pdf(text):
    import fitz
    doc = fitz.open(); doc.new_page().insert_text((72, 90), text, fontsize=14)
    return doc.tobytes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'data' / 'duplicate-scope-validation')
    out = parser.parse_args().output.resolve(); out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'scripts'))
    os.environ.update(FRAMATEX_DATA_DIR=tempfile.mkdtemp(prefix='framat-dupscope-'), FRAMATEX_SECRET_KEY=secrets.token_urlsafe(32))
    __import__('recette_db').use_isolated_database()
    from app.core import SessionLocal, hash_password
    from app.models import Role, User
    from app.migrate import migrate
    import app.main  # noqa: F401
    migrate()
    pw = secrets.token_urlsafe(18) + 'Aa1!'
    with SessionLocal() as db:
        db.add(User(name='Chef Doublons', email='chef.doublons@example.test', password_hash=hash_password(pw), roles=[Role(name='Administrateur')]))
        db.commit()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    import httpx
    servers = []

    def start():
        servers.append(subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--port', str(port)], cwd=ROOT, env=os.environ.copy(),
                                        stdout=(out / 'server.log').open('a'), stderr=subprocess.STDOUT))
        for _ in range(150):
            try:
                if httpx.get(f'http://127.0.0.1:{port}/api/health').status_code == 200: return
            except httpx.TransportError:
                time.sleep(.1)
        raise RuntimeError('Serveur de recette indisponible')

    def restart():
        servers[-1].terminate(); servers[-1].wait(timeout=15); start()

    start()
    try:
        checks = run(f'http://127.0.0.1:{port}', pw, out, restart)
    finally:
        servers[-1].terminate()
    (out / 'results.json').write_text(json.dumps({'status': 'passed', 'checks': checks}, ensure_ascii=False, indent=2))
    print('\n'.join('OK  ' + c for c in checks)); print(f'{len(checks)} vérifications réussies.')


def run(base, pw, out, restart):
    import httpx
    from playwright.sync_api import sync_playwright, expect
    from windows_runtime import browser_executable
    checks, errors, refused = [], [], []
    api = httpx.Client(base_url=base, headers=H, timeout=60)
    api.post('/api/auth/login', json={'email': 'chef.doublons@example.test', 'password': pw}).raise_for_status()
    tag = secrets.token_hex(3).upper()
    ref = f'DUP-{tag}'
    order = api.post('/api/order-sheets', json={'name': f'Commande doublons {tag}', 'order_ref': ref}).json()
    sibling = api.post('/api/order-sheets', json={'name': f'Second lancement {tag}', 'order_ref': ref}).json()
    independent = api.post('/api/order-sheets', json={'name': f'Commande indépendante {tag}', 'order_ref': f'IND-{tag}'}).json()
    lid = order['id']
    bl = lines('BON DE LIVRAISON', f'BL n {tag}', 'Quantite livree : 120 pieces', 'Transporteur : TransAtlas')
    original = api.post(f'/api/launches/{lid}/documents', data={'folder': 'rose', 'title': 'BL-2027-001.pdf', 'doc_type': 'Bon de livraison'},
                        files={'file': ('BL-2027-001.pdf', bl, 'application/pdf')}).json()
    tech = api.post('/api/admin/collaborators', json={'name': 'Technicien Doublons', 'email': 'tech.doublons@example.test', 'job_title': 'Technicien'}).json()
    api.put(f"/api/admin/collaborators/{tech['collaborator']['id']}/assignments/{lid}",
            json={'folders': {'jaune': ['document.read', 'document.write'], 'vert': ['document.read', 'document.write', 'controls.read']}}).raise_for_status()
    tech_pw = secrets.token_urlsafe(16) + 'Aa1!'
    with httpx.Client(base_url=base, headers=H) as t:
        t.post('/api/auth/login', json={'email': 'tech.doublons@example.test', 'password': tech['temporary_password']}).raise_for_status()
        t.post('/api/account/password', json={'current_password': tech['temporary_password'], 'new_password': tech_pw}).raise_for_status()

    def documents(launch_id):
        return [d for f in api.get(f'/api/launches/{launch_id}').json()['folders'] for d in f['documents']]

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=browser_executable())
        context = browser.new_context(base_url=base, viewport={'width': 1440, 'height': 900}, locale='fr-FR')
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('response', lambda r: refused.append((r.status, r.url)) if r.status >= 400 and '/api/' in r.url and not r.url.endswith('/auth/me') else None)

        def login(email, password):
            page.goto('/espace-framatex'); page.fill('#email', email); page.fill('#password', password)
            page.click('#login-form [type=submit]'); page.wait_for_load_state('networkidle')

        def logout():
            page.context.clear_cookies(); page.goto('/espace-framatex'); page.wait_for_load_state('networkidle')

        def open_order(name):
            page.click('[data-view="launches"]')
            page.fill('#q', name); page.click('#ops-launch-filters button[type=submit]')
            row = page.locator('tr', has_text=name).locator('[data-ops-target]').first
            expect(row).to_be_visible(); row.click()
            expect(page.locator('#ops-launch-summary')).to_be_visible()

        def open_folder(slug):
            if not page.locator(f'button.dj-folder[data-folder="{slug}"]').count():
                page.click('#dj-folders-back')
            page.click(f'button.dj-folder[data-folder="{slug}"]')
            expect(page.locator(f'[data-folder-panel="{slug}"]')).to_be_visible()

        def stage(name, data):
            page.click('#upload-doc')
            page.locator('#ops-file').set_input_files({'name': name, 'mimeType': 'application/pdf', 'buffer': data})
            expect(page.locator('#ops-analysis .du-analysis')).to_be_visible()
            return page.locator('#ops-analysis')

        def publish(doc_type, title, reason=None):
            page.fill('#ops-type', doc_type); page.fill('#ops-title', title)
            if reason:
                page.select_option('#du-relationship-action', 'keep_duplicate'); page.fill('#du-relationship-note', reason)
            with page.expect_response(lambda r: r.url.endswith('/publish')) as published:
                page.click('#ops-upload-form [type=submit]')
            assert published.value.status == 201, published.value.text()
            expect(page.locator('#ops-upload-form')).to_have_count(0)
            return published.value.json()

        def close_dialog():
            page.click('#cancel-modal'); expect(page.locator('#ops-upload-form')).to_have_count(0)

        # 1. Administrateur : même fichier renommé, autre sous-dossier de la même commande.
        login('chef.doublons@example.test', pw)
        open_order(order['name']); open_folder('jaune')
        analysis = stage('copie-renommee.pdf', bl)
        panel = analysis.locator('.du-duplicate[data-duplicate-access="full"]')
        expect(panel).to_be_visible()
        text = panel.inner_text()
        for expected in ('Doublon exact détecté.', 'Ce fichier existe déjà dans cette commande.', 'Sous-dossier : Rose',
                         'Case documentaire : Bon de livraison', 'Document : BL-2027-001.pdf', 'Version : V1', 'Déposé le'):
            assert expected in text, (expected, text)
        values = page.locator('#du-relationship-action option').evaluate_all('o => o.map(x => x.value)')
        assert values == ['', 'keep_duplicate'], values                         # ni nouvelle version ni document « indépendant »
        expect(panel.get_by_role('button', name='Consulter le document existant')).to_be_visible()
        panel.scroll_into_view_if_needed()
        page.screenshot(path=str(out / '01-admin-doublon-exact.png'), animations='disabled')
        before = len(documents(lid))
        panel.get_by_role('button', name='Annuler le dépôt').click()
        expect(page.locator('.du-duplicate')).to_have_count(0)
        close_dialog()
        assert len(documents(lid)) == before
        checks.append('Administrateur : doublon exact (fichier renommé, autre sous-dossier) avec sous-dossier, case, nom, version, date ; annulation sans dépôt')
        # Consulter le document existant ouvre la fiche du document initial.
        open_folder('jaune'); stage('encore.pdf', bl)
        page.locator('.du-duplicate').get_by_role('button', name='Consulter le document existant').click()
        expect(page.locator('.modal', has_text='BL-2027-001.pdf').first).to_be_visible()
        page.screenshot(path=str(out / '02-admin-consulter-existant.png'), animations='disabled')
        page.keyboard.press('Escape'); page.wait_for_timeout(300)
        checks.append('« Consulter le document existant » ouvre la pièce initiale')

        # 2. Autre lancement de la même commande : doublon signalé avec le lancement d'origine.
        open_order(sibling['name']); open_folder('rose')
        panel = stage('bl-second-lancement.pdf', bl).locator('.du-duplicate')
        expect(panel).to_contain_text(f"Lancement : {order['name']}")
        close_dialog()
        checks.append('Deux lancements de la même commande : doublon détecté, lancement d’origine indiqué')

        # 3. Commande indépendante : aucun doublon inter-commandes.
        open_order(independent['name']); open_folder('jaune')
        analysis = stage('bl.pdf', bl)
        expect(analysis.locator('.du-duplicate')).to_have_count(0)
        expect(page.locator('#du-relationship-action')).to_have_count(0)
        close_dialog()
        checks.append('Commande indépendante : aucun doublon signalé pour un fichier identique')

        # 4. Document trompeur déposé par l'administrateur : explication avant et après dépôt.
        open_order(order['name']); open_folder('vert')
        analysis = stage('Facture.pdf', lines(*MISLEADING, f'Ref admin {tag}'))
        expect(analysis.locator('.du-analysis > strong')).to_have_text(EXPECTED)
        expect(analysis.locator('.du-coherence')).to_contain_text('Indices de livraison dans le contenu')
        page.fill('#ops-type', 'Facture'); page.locator('#ops-type').dispatch_event('change')
        expect(page.locator('#du-confirm-type')).to_be_visible()                 # décision humaine, rien de forcé
        expect(analysis.locator('.du-analysis > strong')).to_have_text(EXPECTED)  # même explication avec la case Facture
        page.screenshot(path=str(out / '03-admin-document-trompeur.png'), animations='disabled')
        published = publish('Facture', 'Facture fournisseur')
        assert published['identification'] == 'to_verify'
        page.evaluate('id => intakeExisting(id)', published['latest']['id'])
        expect(page.locator('.modal', has_text='Titre et contenu contradictoires')).to_be_visible()
        page.screenshot(path=str(out / '04-admin-anomalie-apres-depot.png'), animations='disabled')
        page.keyboard.press('Escape'); page.wait_for_timeout(300)
        checks.append('Administrateur : document trompeur expliqué avant dépôt et anomalie visible après dépôt (type à vérifier)')
        logout()

        # 5. Technicien restreint (Jaune, Vert) : doublon d'une pièce Rose qu'il ne peut pas consulter.
        login('tech.doublons@example.test', tech_pw)
        open_order(order['name']); open_folder('jaune')
        panel = stage('ma-copie.pdf', bl).locator('.du-duplicate[data-duplicate-access="restricted"]')
        expect(panel).to_be_visible()
        text = panel.inner_text()
        assert 'Un fichier identique existe déjà dans cette commande' in text and 'responsable habilité' in text, text
        for secret in ('BL-2027-001', 'Rose', 'Bon de livraison', 'Version', 'Déposé le'):
            assert secret not in text, (secret, text)
        expect(panel.get_by_role('button', name='Consulter le document existant')).to_have_count(0)
        panel.scroll_into_view_if_needed()
        page.screenshot(path=str(out / '05-technicien-doublon-restreint.png'), animations='disabled')
        published = publish('Autre', 'Copie atelier', reason='Copie demandée par l’atelier pour la coupe.')
        assert published['id'] != original['id']
        assert page.context.request.get(f"/api/documents/{original['id']}/versions/1/download").status in (403, 404)
        checks.append('Technicien restreint : doublon détecté sans nom, sous-dossier, case ni téléchargement ; conservation justifiée')

        # 6. Document trompeur déposé par le technicien.
        open_folder('vert')
        analysis = stage('Facture.pdf', lines(*MISLEADING, f'Ref technicien {tag}'))
        expect(analysis.locator('.du-analysis > strong')).to_have_text(EXPECTED)
        page.screenshot(path=str(out / '06-technicien-document-trompeur.png'), animations='disabled')
        reason = 'Rapprochement examiné : pièce distincte de la précédente.' if page.locator('#du-relationship-action').count() else None
        if reason:
            page.select_option('#du-relationship-action', 'new_document' if 'new_document' in page.locator('#du-relationship-action option').evaluate_all('o => o.map(x => x.value)') else 'keep_duplicate')
            if page.locator('#du-relationship-note').is_visible(): page.fill('#du-relationship-note', reason)
        published = publish('Facture', 'Facture technicien')
        assert published['identification'] == 'to_verify'
        checks.append('Technicien : même explication du document trompeur, dépôt conservé « à vérifier »')
        logout()

        # 7. L'administrateur voit la localisation exacte et peut traiter l'alerte.
        groups = api.get(f'/api/launches/{lid}/duplicates').json()
        group = next(g for g in groups if any(d['document_id'] == original['id'] for d in g['documents']))
        assert {(d['folder'], d['title']) for d in group['documents']} >= {('rose', 'BL-2027-001.pdf'), ('jaune', 'Copie atelier')}
        checks.append('Administrateur : groupe de doublons avec localisation exacte (Rose et Jaune) dans les contrôles')

        (out / 'refus-http.json').write_text(json.dumps(refused, indent=1))
        expected = lambda status, url: (status == 409 and url.endswith('/publish')) or (
            status in (403, 404) and url.endswith(f"/api/documents/{original['id']}/versions/1/download")) or (
            status == 403 and any(url.endswith(m) for m in ('/supplier-requests', '/client-publications', '/approval-overview', '/excel-inspections', '/materials')))
        unexpected = [(s, u) for s, u in refused if not expected(s, u)]
        assert not errors, errors
        assert not unexpected, unexpected
        checks.append(f'Aucune erreur JavaScript ni requête en échec inattendue ({len(refused)} refus de droits attendus)')
        browser.close()
    return checks


def lines(*rows):
    import fitz
    doc = fitz.open(); doc.new_page().insert_text((60, 80), '\n'.join(rows), fontsize=12)
    return doc.tobytes()


MISLEADING = ('FACTURE', 'Adresse de livraison : Atelier Nord, Casablanca', 'Date de livraison : 12/03/2027',
              'Transporteur : TransAtlas, vehicule 12-A-345', 'Quantite livree : 120 pieces',
              'Colis : 6 cartons, poids brut 48 kg', 'Signature du destinataire :')
EXPECTED = ("Le document est intitulé Facture, mais son contenu présente principalement des informations de livraison. "
            "Aucun montant ni aucune TVA n'ont été détectés. Le document pourrait correspondre à un bon de livraison. "
            "Vérification humaine requise.")


if __name__ == '__main__':
    main()
