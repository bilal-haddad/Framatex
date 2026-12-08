"""Recette de l'accès réseau privé HTTPS en mode normal (Linux ; données fictives, base PostgreSQL isolée).

    python scripts/validate_network_access.py --ip 192.168.77.10 --output data/network-access

Démarre le VRAI superviseur (`windows_runtime.py serve`) comme le fait start_network_windows.ps1 : écoute sur
toutes les interfaces, HTTPS avec le certificat local, nom framatex.local annoncé en mDNS, QR sur ce nom.
Un second client joue le téléphone :
1. résolution mDNS de framatex.local → IP du poste ; poignée TLS vérifiée avec l'autorité FRAMATEX
   (chaîne, nom, contraintes de nom) ; HTTP en clair refusé ;
2. QR : adresse https://framatex.local/espace-framatex#/passport/<id>, sans identifiant, mot de passe ni
   jeton ; image PNG identique au QR de cette adresse ;
3. Chromium (iPhone émulé) faisant confiance à l'autorité : scan → connexion → passeport de la bonne commande,
   second scan, modification faite « sur l'ordinateur » visible après « Actualiser », dossier restreint refusé,
   cookie de session Secure ; sans l'autorité : navigation refusée (certificat non approuvé).
Limite : le téléphone est simulé dans le même conteneur (la résolution mDNS est réelle, l'iPhone ne l'est pas).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts')); sys.path.insert(0, str(ROOT))
H = {'X-Framatex-Request': '1'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ip', required=True, help='IPv4 privée du poste (Wi-Fi)')
    parser.add_argument('--port', type=int, default=443)
    parser.add_argument('--output', type=Path, default=ROOT / 'data' / 'network-access')
    args = parser.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    checks = []

    def check(label, ok, detail=''):
        checks.append({'contrôle': label, 'ok': bool(ok), 'détail': str(detail)[:300]})

    work = Path(tempfile.mkdtemp(prefix='framat-network-'))
    import local_tls
    tls = local_tls.ensure(work / 'tls', 'framatex', args.ip)
    password = secrets.token_urlsafe(18) + 'Aa1!'
    env = {**os.environ, 'FRAMATEX_DATA_DIR': str(work / 'data'), 'FRAMATEX_SECRET_KEY': secrets.token_urlsafe(48),
           'FRAMATEX_RUNTIME_HOST': '0.0.0.0', 'FRAMATEX_PUBLIC_BASE_URL': f'https://{args.ip}:{args.port}',
           'FRAMATEX_TLS_CERT': tls['cert'], 'FRAMATEX_TLS_KEY': tls['key'], 'FRAMATEX_TLS_CA': tls['ca_cert'],
           'FRAMATEX_COOKIE_SECURE': '1', 'FRAMATEX_LOCAL_NAME': 'framatex', 'FRAMATEX_QR_LOCAL_NAME': '1',
           'FRAMATEX_EMAIL_WORKER_ENABLED': '0', 'FRAMATEX_DOCUMENT_WORKER_ENABLED': '0'}
    __import__('recette_db').use_isolated_database(env)
    os.environ.update({k: env[k] for k in ('DATABASE_URL', 'FRAMATEX_DATA_DIR', 'FRAMATEX_SECRET_KEY', 'FRAMATEX_AUTO_MIGRATE')})
    log = (out / 'supervisor.log').open('w', encoding='utf-8')
    supervisor = subprocess.Popen([sys.executable, str(ROOT / 'scripts' / 'windows_runtime.py'), 'serve', '--port', str(args.port),
                                   '--no-browser'], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
    import httpx
    local = f'https://127.0.0.1:{args.port}' if args.port != 443 else 'https://127.0.0.1'
    try:
        for _ in range(300):
            if supervisor.poll() is not None:
                raise RuntimeError('Superviseur arrêté ; voir supervisor.log')
            try:
                if httpx.get(local + '/api/health', verify=tls['ca_cert'], timeout=1, trust_env=False).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(.2)
        else:
            raise RuntimeError('Serveur HTTPS non prêt')
        # Comptes et commandes fictifs (base isolée, migrée par le serveur).
        from app.core import SessionLocal, hash_password
        from app.models import Launch, Role, RolePermission, User
        with SessionLocal() as db:
            db.add(User(name='Admin Réseau', email='admin.net@example.test', password_hash=hash_password(password), roles=[Role(name='Administrateur')]))
            db.add(User(name='Atelier Réseau', email='atelier.net@example.test', password_hash=hash_password(password),
                        roles=[Role(name='Atelier Réseau', grants=[RolePermission(action='launch.read'),
                                                                   RolePermission(action='document.read', folder_slug='jaune')])]))
            db.commit()
        name_base = 'https://framatex.local' + ('' if args.port == 443 else f':{args.port}')

        # 1. Ce que fait le téléphone : résolution mDNS puis TLS vérifié.
        from zeroconf import AddressResolver, IPVersion, Zeroconf
        zc = Zeroconf(interfaces=[args.ip])
        try:
            resolver = AddressResolver('framatex.local.')
            resolved = resolver.request(zc, 3000) and [str(a) for a in resolver.ip_addresses_by_version(IPVersion.V4Only)]
        finally:
            zc.close()
        check('mDNS : framatex.local résolu vers l’IP du poste', resolved == [args.ip], resolved)
        context = ssl.create_default_context(cafile=tls['ca_cert'])
        with socket.create_connection((args.ip, args.port), timeout=5) as raw, context.wrap_socket(raw, server_hostname='framatex.local') as conn:
            peer = conn.getpeercert()
        check('TLS vérifié par l’autorité FRAMATEX pour framatex.local (chaîne, nom, contraintes)',
              ('DNS', 'framatex.local') in peer.get('subjectAltName', ()), peer.get('subjectAltName'))
        try:
            httpx.get(f'http://{args.ip}:{args.port}/api/health', timeout=3, trust_env=False)
            plain = 'répond'
        except httpx.HTTPError as exc:
            plain = type(exc).__name__
        check('HTTP en clair refusé sur le port réseau', plain != 'répond', plain)
        try:
            httpx.get(f'https://{args.ip}:{args.port}/api/health', timeout=3, trust_env=False)   # magasin système seul
            untrusted = 'accepté'
        except httpx.HTTPError as exc:
            untrusted = type(exc).__name__
        check('Appareil sans l’autorité FRAMATEX : connexion refusée (pas de contournement)', untrusted != 'accepté', untrusted)

        # 2. QR généré sur l'ordinateur.
        pc = httpx.Client(base_url=local, headers=H, verify=tls['ca_cert'], timeout=30, trust_env=False)
        pc.post('/api/auth/login', json={'email': 'admin.net@example.test', 'password': password}).raise_for_status()
        ids = [pc.post('/api/launches', json={'name': n}).json()['id'] for n in ('Réseau · Costume', 'Réseau · Chemise', 'Réseau · Restreint')]
        with SessionLocal() as db:
            db.get(Launch, ids[2]).restricted = True; db.commit()
        link = pc.get(f'/api/launches/{ids[0]}/paper-link').json()
        expected = f'{name_base}/espace-framatex#/passport/{ids[0]}'
        check('QR : adresse lisible HTTPS du passeport de la commande', link['url'] == expected and link['mobile_ready'], link['url'])
        check('QR : ni identifiant, ni mot de passe, ni jeton, ni paramètre',
              re.fullmatch(r'https://framatex\.local(:\d+)?/espace-framatex#/passport/[0-9a-f-]{36}', link['url'])
              and password not in link['url'] and 'token' not in link['url'].lower() and '@' not in link['url'], link['url'])
        from app.paper_routes import _qr_png
        png = pc.get(f'/api/launches/{ids[0]}/paper-qr.png').content
        check('QR : image identique au QR de cette adresse', png == _qr_png(expected), len(png))
        label = pc.get(f'/api/launches/{ids[0]}/paper-label').text
        visible_label = re.sub(r'data:image/png;base64,[A-Za-z0-9+/=]+', '', label)
        check('Étiquette : QR présent, ni URL, ni identifiant technique', 'base64,' in label and 'http' not in visible_label
              and ids[0] not in visible_label, '')

        # 3. Téléphone (Chromium, iPhone émulé) qui fait confiance à l'autorité, comme après installation du profil.
        from playwright.sync_api import sync_playwright
        home = work / 'phone-home'; (home / '.pki' / 'nssdb').mkdir(parents=True)
        subprocess.run(['certutil', '-d', f'sql:{home}/.pki/nssdb', '-N', '--empty-password'], check=True)
        subprocess.run(['certutil', '-d', f'sql:{home}/.pki/nssdb', '-A', '-t', 'C,,', '-n', 'FRAMATEX Reseau prive', '-i', tls['ca_cert']], check=True)
        resolver_rule = f'--host-resolver-rules=MAP framatex.local {args.ip}'   # iOS résout .local en mDNS (vérifié en 1.)
        direct = '--no-proxy-server'                                            # téléphone sur le Wi-Fi : connexion directe
        phone_env = {k: v for k, v in os.environ.items() if 'proxy' not in k.lower()}
        chromium = shutil.which('chromium') or shutil.which('google-chrome')
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chromium, headless=True, args=[resolver_rule, direct], env={**phone_env, 'HOME': str(home)})
            phone = browser.new_context(**pw.devices['iPhone 13']); page = phone.new_page()
            errors = []; page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.goto(link['url'], wait_until='networkidle')
            check('Scan : page servie en HTTPS de confiance, écran de connexion', page.url.startswith('https://framatex.local')
                  and page.locator('#login-form').is_visible(), page.url)
            page.fill('#email', 'atelier.net@example.test'); page.fill('#password', password); page.keyboard.press('Enter')
            page.wait_for_selector(f'[data-passport-id="{ids[0]}"]', timeout=15000)
            check('Après connexion : passeport de la bonne commande', 'Réseau · Costume' in page.inner_text('.mobile-passport'), '')
            cookie = next((c for c in phone.cookies() if c['httpOnly']), {})
            check('Cookie de session Secure, HttpOnly, SameSite=Strict', cookie.get('secure') and cookie.get('sameSite') == 'Strict', cookie.get('name'))
            second = pc.get(f'/api/launches/{ids[1]}/paper-link').json()['url']
            page.goto(second); page.wait_for_selector(f'[data-passport-id="{ids[1]}"]', timeout=15000)
            check('Second scan d’une autre commande : bon passeport', 'Réseau · Chemise' in page.inner_text('.mobile-passport'), '')
            before = page.inner_text('.mobile-passport')
            pc.post(f'/api/launches/{ids[1]}/documents', data={'folder': 'jaune', 'title': 'Fiche ajoutée sur ordinateur', 'doc_type': 'Fiche technique'},
                    files={'file': ('fiche.txt', b'FICHE TECHNIQUE reseau', 'text/plain')}).raise_for_status()
            page.click('#passport-refresh'); page.wait_for_timeout(1500)
            check('Modification faite sur l’ordinateur visible après « Actualiser »', page.inner_text('.mobile-passport') != before, '')
            page.goto(pc.get(f'/api/launches/{ids[0]}/paper-link').json()['url'].replace(ids[0], ids[2]))
            page.wait_for_selector('.passport-problem', timeout=15000)
            check('Commande restreinte : refus explicite, aucune donnée', 'Réseau · Restreint' not in page.inner_text('body'), '')
            page.screenshot(path=str(out / 'telephone-passeport.png'))
            check('Aucune erreur JavaScript côté téléphone', not errors, errors[:2])
            phone.close(); browser.close()
            plain_browser = pw.chromium.launch(executable_path=chromium, headless=True, args=[resolver_rule, direct], env=phone_env)
            other = plain_browser.new_page()
            try:
                other.goto(link['url'], timeout=10000); refused = ''
            except Exception as exc:
                refused = str(exc).split('\n')[0]
            check('Téléphone sans le certificat installé : accès refusé par le navigateur', 'ERR_CERT' in refused, refused)
            plain_browser.close()
        runtime = json.loads((work / 'data' / 'runtime.json').read_text(encoding='utf-8'))
        check('Superviseur : adresse affichée sans port (443) et nom local annoncé',
              runtime.get('url') == name_base + '/' and runtime.get('local_name') == name_base + '/', runtime.get('url'))
    finally:
        supervisor.terminate()
        try:
            supervisor.wait(timeout=20)
        except subprocess.TimeoutExpired:
            supervisor.kill()
        log.close()
        shutil.rmtree(work, ignore_errors=True)
    (out / 'report.json').write_text(json.dumps(checks, ensure_ascii=False, indent=1), encoding='utf-8')
    for c in checks:
        print(('OK  ' if c['ok'] else 'ÉCHEC ') + c['contrôle'] + ('' if c['ok'] else f" — {c['détail']}"))
    failed = [c for c in checks if not c['ok']]
    print(f'{len(checks) - len(failed)}/{len(checks)} vérifications réussies.')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
