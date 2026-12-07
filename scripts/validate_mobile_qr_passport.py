"""Recette Chromium du passeport QR sur un vrai backend (PostgreSQL isolé, données fictives).

    python scripts/validate_mobile_qr_passport.py --output data/mobile-qr-passport

Base : FRAMATEX_RECETTE_DATABASE_URL (base PostgreSQL de recette créée puis supprimée), sinon SQLite
temporaire. Téléphone émulé (iPhone 13 puis 430 px), vrais clics, vraie API :
1. QR ouvert déconnecté → connexion → retour automatique sur le passeport du bon dossier ;
2. lisibilité : contraste du titre du passeport ≥ 4,5:1 ;
3. second QR dans le même onglet → le nouveau dossier s'affiche ;
4. bouton retour du téléphone → passeport précédent, puis Dossier Jaune → retour au passeport ;
5. actualisation : document ajouté côté serveur visible après « Actualiser » et au retour sur l'onglet ;
6. QR inconnu → « Dossier introuvable » ; dossier restreint pour un collaborateur → message explicite,
   jamais l'écran précédent ; sans session → aucun accès au passeport ;
7. adresse encodée cohérente (portée locale signalée) ; « Intégrité de la version » dans le dossier ;
8. aucun débordement horizontal ni erreur JavaScript. Écrit report.json et des captures (jamais dans le dépôt).
"""
from __future__ import annotations

import argparse
import json
import secrets
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # paquet app : amorçage des comptes fictifs
from validate_landing_motion import server  # noqa: E402  (serveur temporaire sur base isolée)

H = {'X-Framatex-Request': '1'}
UNKNOWN = '00000000-0000-4000-8000-000000000000'
CONTRAST = """el => { const rgb = s => s.match(/\\d+(\\.\\d+)?/g).slice(0, 3).map(Number);
  const lum = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * r + .7152 * g + .0722 * b; };
  let bg = 'rgba(0, 0, 0, 0)', n = el; while (n && /rgba\\(0, 0, 0, 0\\)|transparent/.test(bg)) { bg = getComputedStyle(n).backgroundColor; n = n.parentElement; }
  const a = lum(rgb(getComputedStyle(el).color)), b = lum(rgb(bg)); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); }"""


def seed(base, password):
    """Comptes et dossiers fictifs dans la base isolée du serveur de recette."""
    import httpx
    from app.core import SessionLocal, hash_password
    from app.models import Launch, Role, RolePermission, User
    with SessionLocal() as db:
        db.add(User(name='Admin QR', email='admin.qr@example.test', password_hash=hash_password(password),
                    roles=[Role(name='Administrateur')]))
        db.add(User(name='Réception QR', email='reception.qr@example.test', password_hash=hash_password(password),
                    roles=[Role(name='Réception QR', grants=[RolePermission(action='launch.read'),
                                                             RolePermission(action='document.read', folder_slug='rose')])]))
        db.commit()
    admin = httpx.Client(base_url=base, headers=H, timeout=30)
    admin.post('/api/auth/login', json={'email': 'admin.qr@example.test', 'password': password}).raise_for_status()
    ids = []
    for name in ('Recette QR · Costume', 'Recette QR · Chemise', 'Recette QR · Dossier restreint'):
        r = admin.post('/api/launches', json={'name': name}); r.raise_for_status(); ids.append(r.json()['id'])
    with SessionLocal() as db:
        db.get(Launch, ids[2]).restricted = True
        db.commit()
    return admin, ids


def passport_text(page):
    return page.evaluate("(() => { const m = document.querySelector('.mobile-passport[data-passport-id]');"
                         " return m ? m.innerText : ''; })()")


def run(page, base, password, admin, ids, out, width, checks):
    label = f'{width}px'
    page.goto(f'{base}/espace-framatex#/passport/{ids[0]}', wait_until='networkidle')
    login_shown = page.locator('input[type=password]').count() > 0
    page.fill('input[type=email]', 'admin.qr@example.test'); page.fill('input[type=password]', password)
    page.keyboard.press('Enter'); page.wait_for_selector(f'[data-passport-id="{ids[0]}"]', timeout=15000)
    checks.append((label, 'QR déconnecté → connexion → passeport du bon dossier',
                   login_shown and 'Recette QR · Costume' in passport_text(page) and page.url.endswith(f'#/passport/{ids[0]}'), page.url))
    ratio = page.locator('.passport-hero h1').evaluate(CONTRAST)
    checks.append((label, 'titre du passeport lisible (contraste ≥ 4,5:1)', ratio >= 4.5, round(ratio, 2)))
    stamp = page.locator('#passport-updated').inner_text()
    checks.append((label, 'heure d’actualisation affichée', stamp.startswith('Actualisé à'), stamp))
    page.screenshot(path=str(out / f'passeport-{width}.png'), full_page=True)

    # Second QR scanné dans le même onglet (changement d'ancre).
    page.evaluate(f"location.hash = '#/passport/{ids[1]}'")
    page.wait_for_selector(f'[data-passport-id="{ids[1]}"]', timeout=10000)
    checks.append((label, 'second QR dans le même onglet → nouveau dossier affiché', 'Recette QR · Chemise' in passport_text(page), None))
    # Bouton retour du téléphone.
    page.go_back(); page.wait_for_selector(f'[data-passport-id="{ids[0]}"]', timeout=10000)
    checks.append((label, 'bouton retour → passeport précédent', 'Recette QR · Costume' in passport_text(page), page.url))
    page.click('#passport-open'); page.wait_for_url(lambda url: '#/launch/' in url, timeout=15000)
    page.wait_for_timeout(1200)
    opened = page.locator('.mobile-passport').count() == 0
    page.go_back(); page.wait_for_selector(f'[data-passport-id="{ids[0]}"]', timeout=15000)
    checks.append((label, 'Dossier Jaune ouvert puis retour au passeport', opened and page.url.endswith(f'#/passport/{ids[0]}'), page.url))

    # Actualisation : un document ajouté côté serveur apparaît après « Actualiser » puis au retour sur l'onglet.
    before = page.locator('.passport-folder').first.inner_text()
    admin.post(f'/api/launches/{ids[0]}/documents', data={'folder': 'jaune', 'title': f'Fiche {width}', 'doc_type': 'Autre'},
               files={'file': (f'fiche-{width}.txt', f'Fiche technique fictive {secrets.token_hex(4)}'.encode(), 'text/plain')}).raise_for_status()
    page.click('#passport-refresh'); page.wait_for_timeout(1500)
    after = page.locator('.passport-folder').first.inner_text()
    checks.append((label, '« Actualiser » recharge les données du serveur', before != after, {'avant': before[:60], 'après': after[:60]}))
    admin.post(f'/api/launches/{ids[0]}/documents', data={'folder': 'jaune', 'title': f'Fiche bis {width}', 'doc_type': 'Autre'},
               files={'file': (f'fiche-bis-{width}.txt', f'Autre fiche {secrets.token_hex(4)}'.encode(), 'text/plain')}).raise_for_status()
    page.evaluate("paperPassportState.loadedAt = Date.now() - 60000; document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(1800)
    again = page.locator('.passport-folder').first.inner_text()
    checks.append((label, 'retour sur l’onglet : passeport ancien rechargé automatiquement', again != after, again[:60]))

    # Renommage : chaque document du Dossier Jaune propose « Intégrité de la version » (plus « Passeport »).
    page.click('#passport-open'); page.wait_for_url(lambda url: '#/launch/' in url, timeout=15000); page.wait_for_timeout(1500)
    html = page.content()
    checks.append((label, 'documents du dossier : « Intégrité de la version » (ancien « Passeport numérique »)',
                   'Intégrité de la version' in html and 'Passeport numérique</button>' not in html, None))
    page.go_back(); page.wait_for_selector(f'[data-passport-id="{ids[0]}"]', timeout=15000)
    # QR inconnu : message explicite, jamais l'écran précédent.
    page.evaluate(f"location.hash = '#/passport/{UNKNOWN}'")
    page.wait_for_selector('.passport-problem', timeout=10000)
    problem = page.locator('.passport-problem').inner_text()
    checks.append((label, 'QR inconnu → « Dossier introuvable », aucun dossier précédent affiché',
                   'Dossier introuvable' in problem and 'Recette QR' not in page.locator('main').first.inner_text(), problem[:80]))
    page.screenshot(path=str(out / f'introuvable-{width}.png'))
    overflow = page.evaluate('document.documentElement.scrollWidth - innerWidth')
    checks.append((label, 'aucun débordement horizontal', overflow <= 0, overflow))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('data/mobile-qr-passport'))
    args = parser.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright
    checks, errors = [], []
    password = secrets.token_urlsafe(18) + 'Aa1!'
    with server(out) as base, sync_playwright() as pw:
        admin, ids = seed(base, password)
        link = admin.get(f'/api/launches/{ids[0]}/paper-link').json()
        checks.append(('API', 'adresse encodée cohérente (portée locale signalée hors réseau)',
                       link['url'].endswith(f'/espace-framatex#/passport/{ids[0]}') and (link['scope'] == 'network' or bool(link['warning'])),
                       {'url': link['url'], 'scope': link['scope']}))
        browser = pw.chromium.launch(executable_path=shutil.which('chromium') or shutil.which('google-chrome'), headless=True)
        try:
            phones = ((390, pw.devices['iPhone 13']), (430, {**pw.devices['iPhone 13'], 'viewport': {'width': 430, 'height': 932}}))
            for width, device in phones:
                context = browser.new_context(**device); page = context.new_page()
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                run(page, base, password, admin, ids, out, width, checks)
                context.close()
            # Collaborateur sans droit sur le dossier restreint : message explicite.
            context = browser.new_context(**pw.devices['iPhone 13']); page = context.new_page()
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.goto(f'{base}/espace-framatex#/passport/{ids[2]}', wait_until='networkidle')
            page.fill('input[type=email]', 'reception.qr@example.test'); page.fill('input[type=password]', password)
            page.keyboard.press('Enter'); page.wait_for_selector('.passport-problem', timeout=15000)
            problem = page.locator('.passport-problem').inner_text()
            checks.append(('390px collaborateur', 'dossier restreint → message explicite (non autorisé ou introuvable)',
                           ('Accès non autorisé' in problem or 'Dossier introuvable' in problem) and 'Dossier restreint' not in problem, problem[:80]))
            page.screenshot(path=str(out / 'non-autorise-390.png'))
            page.evaluate(f"location.hash = '#/passport/{ids[0]}'")
            page.wait_for_selector(f'[data-passport-id="{ids[0]}"]', timeout=10000)
            folders = page.locator('.passport-folder').all_inner_texts()
            checks.append(('390px collaborateur', 'dossier autorisé : sous-dossiers interdits signalés « Accès non autorisé »',
                           any('Accès non autorisé' in f for f in folders) and any('document' in f for f in folders), folders))
            # Déconnexion puis connexion d'un autre compte sur le même téléphone : l'écran du compte
            # précédent n'est pas rouvert (l'ancre est effacée à la déconnexion).
            page.locator('#passport-open').click()
            page.wait_for_url(lambda url: '#/launch/' in url, timeout=10000)
            page.locator('#logout').dispatch_event('click')
            page.wait_for_selector('#login-form', timeout=10000)
            cleared = page.evaluate('location.hash')
            page.fill('input[type=email]', 'admin.qr@example.test'); page.fill('input[type=password]', password)
            page.keyboard.press('Enter'); page.wait_for_selector('#fx-welcome-title', timeout=15000)
            checks.append(('390px changement de compte', 'déconnexion : ancre effacée, le compte suivant arrive sur son tableau de bord',
                           cleared == '' and page.locator('.mobile-passport').count() == 0 and '#/launch/' not in page.url,
                           {'ancre après déconnexion': cleared, 'url': page.url}))
            context.close()
        finally:
            browser.close()
        import httpx
        anonymous = httpx.get(f'{base}/api/launches/{ids[0]}/order-passport', headers=H)
        checks.append(('API', 'passeport refusé sans session', anonymous.status_code == 401, anonymous.status_code))
    checks.append(('global', 'aucune erreur JavaScript', not errors, errors[:3]))
    report = [{'vue': v, 'contrôle': c, 'ok': bool(ok), 'détail': d} for v, c, ok, d in checks]
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    for r in report:
        print(('OK  ' if r['ok'] else 'ÉCHEC ') + f"[{r['vue']}] {r['contrôle']}" + ('' if r['ok'] else f" — {r['détail']}"))
    failed = [r for r in report if not r['ok']]
    print(f'{len(report) - len(failed)}/{len(report)} vérifications réussies.')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
