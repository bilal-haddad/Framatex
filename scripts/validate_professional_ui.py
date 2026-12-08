"""Recette Chromium : aucune mention technique visible dans les interfaces (backend réel, données fictives).

    python scripts/validate_professional_ui.py --output data/professional-ui

Parcourt la landing, l'Espace FRAMATEX (administrateur puis collaborateur limité), l'Espace Client, chaque
rubrique du menu, chaque sous-dossier et onglet du Dossier Jaune, les fenêtres (document, QR, confirmation),
l'étiquette imprimable et le passeport mobile. Le texte visible (et les infobulles, champs et libellés
d'accessibilité) est comparé à une liste de mentions interdites : adresse locale, localhost/127.0.0.1, mode
démo, prototype, recette, PowerShell, chemins et scripts, variables d'environnement, UUID bruts, diagnostics.
Base : FRAMATEX_RECETTE_DATABASE_URL (créée puis supprimée). Écrit report.json (jamais dans le dépôt).
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_landing_motion import server  # noqa: E402

H = {'X-Framatex-Request': '1'}
FORBIDDEN = {
    'adresse locale / mode local': r'\b(adresse locale|mode local|en local)\b',
    'localhost / 127.0.0.1': r'localhost|127\.0\.0\.1|0\.0\.0\.0',
    'mode démo': r'\bmode d[ée]mo|\bd[ée]monstration\b|\bdémo\b',
    'prototype / développement': r'\bprototype\b|environnement de d[ée]veloppement|en cours de d[ée]veloppement',
    'recette / outil de test': r'\brecette\b|outils? de test',
    'PowerShell / scripts': r'PowerShell|\.ps1\b|\.cmd\b|scripts?[\\/]|\bpython -m\b|\bpip install\b',
    'chemin de fichier': r'[A-Z]:\\|/home/|/srv/|/tmp/',
    "variable d'environnement": r'FRAMATEX_[A-Z_]{3,}|\.env\b|PGPASSWORD',
    'UUID brut': r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b',
    'adresse encodée / URL technique': r'[Aa]dresse encod[ée]e|https?://',
    'diagnostic développeur': r'Traceback|stack trace|Internal Server Error|\bundefined\b|\bnull\b|\[object Object\]|NaN\b',
}
# Contenus du jeu d'essai fictif (app/seed_operations_demo.py) : ce sont des DONNÉES saisies, pas l'interface.
SEED_DATA = re.compile(r"D[ÉE]MO(NSTRATION)? A[–-]E|\bD[ée]mo [A-E] ·|\(d[ée]monstration\)|Cas fictifs pour la recette")
# Texte visible + attributs lus par l'utilisateur (infobulle, champ, lecteur d'écran).
VISIBLE = """() => {
  const out = [document.title];
  const walk = root => { const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const n = w.currentNode, el = n.parentElement; if (!el || !n.textContent.trim()) continue;
      if (el.closest('script,style,noscript,template,[hidden],[aria-hidden="true"]')) continue;
      const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      const r = el.getBoundingClientRect(); if (!r.width && !r.height) continue; out.push(n.textContent.trim()); } };
  walk(document.body);
  document.querySelectorAll('[title],[placeholder],[aria-label],img[alt],input[type=submit][value],button[value]').forEach(el => {
    if (el.closest('[hidden]')) return;
    for (const a of ['title', 'placeholder', 'aria-label', 'alt']) if (el.getAttribute(a)) out.push(el.getAttribute(a)); });
  return out.join('\\n'); }"""


def seed(base, password):
    import httpx
    from app.core import SessionLocal, hash_password
    from app.models import Role, RolePermission, User
    from app.seed_operations_demo import seed as seed_operations
    with SessionLocal() as db:
        admin = User(name='Administratrice Pro', email='admin.pro@example.test', password_hash=hash_password(password),
                     roles=[Role(name='Administrateur')])
        db.add(admin)
        db.add(User(name='Collaborateur Pro', email='collab.pro@example.test', password_hash=hash_password(password),
                    roles=[Role(name='Méthodes Pro', grants=[RolePermission(action='launch.read'),
                                                            RolePermission(action='document.read', folder_slug='jaune'),
                                                            RolePermission(action='document.upload', folder_slug='jaune')])]))
        db.commit(); db.refresh(admin)
        seed_operations(db, admin)
    client = httpx.Client(base_url=base, headers=H, timeout=30)
    client.post('/api/client/register', json={'raison_sociale': 'Atelier Exemple', 'nom_contact': 'Client Pro',
                'email': 'client.pro@example.test', 'telephone': '0600000000', 'adresse': '1 rue Exemple',
                'pays': 'Maroc', 'password': password}).raise_for_status()
    admin_http = httpx.Client(base_url=base, headers=H, timeout=30)
    admin_http.post('/api/auth/login', json={'email': 'admin.pro@example.test', 'password': password}).raise_for_status()
    account = next(c for c in admin_http.get('/api/admin/clients').json() if c['email'] == 'client.pro@example.test')
    admin_http.patch(f"/api/admin/clients/{account['id']}/status", json={'status': 'active'}).raise_for_status()
    client.post('/api/client/login', json={'email': 'client.pro@example.test', 'password': password}).raise_for_status()
    client.post('/api/client/order-requests', json={'article': 'Veste exemple', 'quantite': 120, 'status': 'submitted',
                'date_souhaitee': (date.today() + timedelta(days=60)).isoformat()}).raise_for_status()
    launches = admin_http.get('/api/launches').json()
    return admin_http, launches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('data/professional-ui'))
    args = parser.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    import os
    # Accès mobile activé (cas d'usage nominal) : fenêtre QR et étiquette avec QR. Le cas « indisponible »
    # est couvert par tests/test_paper.py.
    os.environ.setdefault('FRAMATEX_PUBLIC_BASE_URL', 'https://framatex.local')
    from playwright.sync_api import sync_playwright
    password = secrets.token_urlsafe(18) + 'Aa1!'
    findings, visited, errors = [], [], []

    def scan(page, where):
        try:
            text = page.evaluate(VISIBLE)
        except Exception as exc:   # page en cours de rechargement : relire une fois
            page.wait_for_timeout(500); text = page.evaluate(VISIBLE)
        visited.append(where)
        for label, pattern in FORBIDDEN.items():
            for match in re.finditer(pattern, text, re.I if label not in {'UUID brut', "variable d'environnement"} else 0):
                line = next((l for l in text.splitlines() if match.group(0) in l), match.group(0))
                if SEED_DATA.search(line):
                    continue
                findings.append({'écran': where, 'type': label, 'extrait': line[:160]})

    def settle(page):
        page.wait_for_load_state('networkidle'); page.wait_for_timeout(250)

    with server(out) as base, sync_playwright() as pw:
        admin_http, launches = seed(base, password)
        browser = pw.chromium.launch(executable_path=shutil.which('chromium') or shutil.which('google-chrome'), headless=True)
        try:
            ctx = browser.new_context(viewport={'width': 1440, 'height': 900}); page = ctx.new_page()
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.goto(base + '/', wait_until='networkidle'); scan(page, 'Landing')
            page.goto(base + '/espace-framatex', wait_until='networkidle'); scan(page, 'Connexion FRAMATEX')

            def internal(email, who):
                page.goto(base + '/espace-framatex', wait_until='networkidle')
                page.fill('#email', email); page.fill('#password', password); page.click('#login-form [type=submit]')
                page.wait_for_selector('.sidebar', timeout=15000); settle(page); scan(page, f'{who} · accueil')
                views = page.eval_on_selector_all('.sidebar [data-view]', 'els => [...new Set(els.map(e => e.dataset.view))]')
                for view in views:
                    page.evaluate(f"navigate('{view}')"); settle(page); scan(page, f'{who} · {view}')
                    for attr in ('data-acc-tab', 'data-email-tab'):      # onglets internes (administration, messagerie)
                        for tab in page.eval_on_selector_all(f'[{attr}]', f"els => els.map(e => e.getAttribute('{attr}'))"):
                            target = page.locator(f'[{attr}="{tab}"]').first
                            if target.is_visible():
                                target.click(); settle(page); scan(page, f'{who} · {view} · onglet {tab}')
                    if overlay_open(page):
                        scan(page, f'{who} · {view} · fenêtre'); page.evaluate('closeModal()')
                for launch in launches[:2]:
                    page.evaluate(f"openLaunch('{launch['id']}')"); settle(page); scan(page, f"{who} · dossier {launch['name']}")
                    for tab in page.eval_on_selector_all('[data-dj-tab]', 'els => els.map(e => e.dataset.djTab)'):
                        page.locator(f'[data-dj-tab="{tab}"]').first.click(); settle(page); scan(page, f'{who} · dossier · onglet {tab}')
                    for folder in ('jaune', 'rose', 'bleu', 'vert'):
                        page.evaluate(f"openLaunch('{launch['id']}', '{folder}')"); settle(page)
                        card = page.locator(f'.dj-folder[data-folder="{folder}"]:not(.is-locked)').first
                        if card.count() and card.is_visible():
                            card.click(); settle(page)
                        scan(page, f'{who} · sous-dossier {folder}')
                        doc = page.locator(f'[data-folder-panel="{folder}"] [data-history]').first
                        if doc.count() and doc.is_visible():
                            doc.click(); settle(page); scan(page, f'{who} · fiche document ({folder})')
                            for button in ('#ops-doc-passport', '#ops-doc-intake', '#ops-doc-review'):
                                if page.locator(button).count():
                                    page.locator(button).click(); settle(page); scan(page, f'{who} · document {button}')
                                    if not overlay_open(page): break
                            if overlay_open(page): page.evaluate('closeModal()')
                            doc.click(); settle(page)
                            if page.locator('#ops-document-delete').count():          # fenêtre de confirmation
                                page.locator('#ops-document-delete').click(); settle(page); scan(page, f'{who} · confirmation de suppression')
                            if overlay_open(page): page.evaluate('closeModal()')
                    page.evaluate('paperQR()'); settle(page); scan(page, f'{who} · fenêtre QR')
                    page.evaluate('closeModal()')
                page.evaluate(f"paperOrderPassport('{launches[0]['id']}')"); settle(page); scan(page, f'{who} · passeport')
                page.locator('#logout').dispatch_event('click'); page.wait_for_selector('#login-form', timeout=10000)

            def overlay_open(p):
                return bool(p.evaluate("!!document.querySelector('#overlay-root .modal')"))

            internal('admin.pro@example.test', 'Administrateur')
            internal('collab.pro@example.test', 'Collaborateur')
            label = admin_http.get(f"/api/launches/{launches[0]['id']}/paper-label")
            page.set_content(label.text); scan(page, 'Étiquette imprimable')
            ctx.close()

            for width, name in ((1440, 'ordinateur'), (390, 'mobile')):
                ctx = browser.new_context(viewport={'width': width, 'height': 900}); page = ctx.new_page()
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                page.goto(base + '/espace-client#/connexion', wait_until='networkidle'); scan(page, f'Client {name} · connexion')
                page.goto(base + '/espace-client#/inscription', wait_until='networkidle'); scan(page, f'Client {name} · inscription')
                page.goto(base + '/espace-client#/connexion', wait_until='networkidle')
                page.locator('input[type=email]').first.fill('client.pro@example.test')
                page.locator('input[type=password]').first.fill(password); page.keyboard.press('Enter')
                page.wait_for_url(lambda url: '#/connexion' not in url, timeout=15000); settle(page)
                for route in ('demandes', 'documents-demandes', 'documents-transmis', 'documents', 'notifications', 'compte'):
                    page.goto(f'{base}/espace-client#/{route}'); settle(page); scan(page, f'Client {name} · {route}')
                ctx.close()
        finally:
            browser.close()
    report = {'écrans': len(visited), 'mentions': findings, 'erreurs_js': errors[:5], 'parcours': visited}
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    for f in findings:
        print(f"ÉCHEC [{f['écran']}] {f['type']} : {f['extrait']}")
    print(f"{len(visited)} écrans parcourus ; {len(findings)} mention(s) technique(s) ; {len(errors)} erreur(s) JavaScript.")
    sys.exit(1 if findings or errors else 0)


if __name__ == '__main__':
    main()
