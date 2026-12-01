"""Recette Chromium de la landing interactive (options validées A1 + B1 + B3, espaces « option 1 »).

    python scripts/validate_landing_interactive.py --output data/landing-interactive [--video]

Vrais clics et vrai défilement, à 1440 et 390 px :
- en-tête : barre supérieure repliée au défilement, hauteur réduite, section active soulignée en
  descendant puis en remontant ;
- clics réels sur les accès « Espace Client » / « Espace FRAMATEX » (en-tête et cartes) :
  chaque page de connexion s'ouvre, puis retour ;
- clavier : les accès sont atteignables à la tabulation et la carte réagit au focus ;
- mobile : menu ouvert/fermé (Échap), accès présents dans le menu, aucun débordement ;
- mouvement réduit : aucune animation de titre, contenu visible ; sans JavaScript : tout reste lisible ;
- aucune erreur JavaScript. Écrit report.json, des captures et, avec --video, une vidéo du défilement.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_landing_motion import server  # noqa: E402  (serveur temporaire sur base isolée)


def run_desktop(browser, base, out, checks, video):
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='no-preference')
    page = context.new_page(); errors = []
    frames_dir = out / 'frames'; frame = [0]
    if video:
        shutil.rmtree(frames_dir, ignore_errors=True); frames_dir.mkdir(parents=True)
    def shoot():
        # Preuve vidéo : une image à chaque pas de défilement réel (assemblée ensuite par ffmpeg).
        if video:
            page.screenshot(path=str(frames_dir / f'{frame[0]:04d}.jpg'), type='jpeg', quality=72); frame[0] += 1
    # Erreurs comptées sur la landing seulement (les pages de connexion sondent la session : 401 attendu).
    on_landing = lambda: page.url.split('#')[0].rstrip('/') == base.rstrip('/')
    page.on('pageerror', lambda exc: on_landing() and errors.append(str(exc)))
    page.on('console', lambda msg: msg.type == 'error' and on_landing() and errors.append(msg.text))
    page.goto(base + '/', wait_until='networkidle')
    for _ in range(8):
        shoot(); page.wait_for_timeout(350)
    head = lambda: page.evaluate("""() => { const h=document.querySelector('[data-header]');
        return {scrolled:h.classList.contains('is-scrolled'), top:document.querySelector('.topbar').getBoundingClientRect().height,
                bar:document.querySelector('.mainbar .header-inner').getBoundingClientRect().height,
                active:[...document.querySelectorAll('[data-scrollspy] a.is-active')].map(a=>a.getAttribute('href'))}; }""")
    start = head()
    checks.append(('1440', 'en-tête complet en haut de page (barre institutionnelle visible)', not start['scrolled'] and start['top'] > 30 and not start['active'], start))
    page.screenshot(path=str(out / 'haut-1440.png'))
    # Effet « l'image rétrécit » : la photo du hero devient une carte arrondie en descendant, puis revient.
    shrink = lambda: page.evaluate("(()=>{const s=getComputedStyle(document.querySelector('.hero-photo'));return {scale:new DOMMatrixReadOnly(s.transform).a,radius:parseFloat(s.borderTopLeftRadius)}})()")
    at_top = shrink(); page.evaluate('scrollTo(0, 420)'); page.wait_for_timeout(700); scrolled = shrink()
    page.evaluate('scrollTo(0, 0)'); page.wait_for_timeout(700); back = shrink()
    checks.append(('1440', 'hero : la photo rétrécit en carte au défilement et reprend sa taille en haut',
                   at_top['scale'] > .99 and scrolled['scale'] < .93 and scrolled['radius'] > 10 and back['scale'] > .99,
                   {'haut': at_top, 'défilé': scrolled, 'retour': back}))
    # Défilement descendant réel (molette), section par section.
    seen = []
    for _ in range(40):
        page.mouse.wheel(0, 420); page.wait_for_timeout(160); shoot()
        state = head()
        if state['active'] and state['active'][0] not in seen:
            seen.append(state['active'][0])
    compact = head()
    checks.append(('1440', 'en-tête compact au défilement (barre supérieure repliée, hauteur réduite)', compact['scrolled'] and compact['top'] < 1 and compact['bar'] < 70, compact))
    checks.append(('1440', 'section active suivie en descendant', seen[:4] == ['#solution', '#savoir-faire', '#equipe', '#partenariat'], seen))
    # Remontée réelle : l'ordre inverse est suivi.
    seen_up = []
    for _ in range(60):
        page.mouse.wheel(0, -420); page.wait_for_timeout(140); shoot()
        state = head()
        if state['active'] and (not seen_up or seen_up[-1] != state['active'][0]):
            seen_up.append(state['active'][0])
    final = head()
    checks.append(('1440', 'section active suivie en remontant, rien d\'actif en haut', seen_up[:4] == ['#partenariat', '#equipe', '#savoir-faire', '#solution'] and not final['active'] and not final['scrolled'], {'remontée': seen_up, 'fin': final}))

    # Cartes d'espace : révélées, survol et focus.
    page.locator('#espaces').scroll_into_view_if_needed(); page.wait_for_timeout(1600)
    shown = page.locator('.portal').evaluate_all('els=>els.map(e=>+getComputedStyle(e).opacity)')
    checks.append(('1440', 'deux cartes d\'espace révélées côte à côte', shown == [1, 1] and abs(page.locator('.portal').nth(0).bounding_box()['y'] - page.locator('.portal').nth(1).bounding_box()['y']) < 2, shown))
    page.locator('.portal-cta').nth(1).focus(); page.wait_for_timeout(700)
    lifted = page.locator('.portal').nth(1).evaluate("el=>new DOMMatrixReadOnly(getComputedStyle(el).transform).m42")
    checks.append(('1440', 'focus clavier sur une carte : carte levée, bouton net', lifted <= -3.5, lifted))
    page.screenshot(path=str(out / 'espaces-focus-1440.png'))

    # Clics réels sur chaque accès.
    targets = [('en-tête Client', '.nav-access a[href="/espace-client"]'), ('en-tête FRAMATEX', '.nav-access a[href="/espace-framatex"]'),
               ('carte Client', '.portal-client .portal-cta'), ('carte FRAMATEX', '.portal-internal .portal-cta')]
    for label, selector in targets:
        page.goto(base + '/', wait_until='networkidle'); page.wait_for_timeout(400)
        link = page.locator(selector).first; link.scroll_into_view_if_needed(); page.wait_for_timeout(500)
        href = link.get_attribute('href'); link.click(); page.wait_for_load_state('networkidle'); page.wait_for_timeout(600)
        if href == '/espace-client':   # accueil public de l'Espace Client : connexion ou création de compte
            ok = page.url.endswith(href) and page.locator('a[href="#/connexion"]').count() > 0
        else:                          # Espace FRAMATEX : formulaire de connexion
            ok = page.url.endswith(href) and page.locator('input[type="password"]').count() > 0
        checks.append(('1440', f"clic {label} → {href} (page d'accès affichée)", ok, page.url))
        page.go_back(wait_until='networkidle')
    # Clavier depuis le haut : les deux accès de l'en-tête sont atteints par tabulation.
    page.goto(base + '/', wait_until='networkidle'); page.wait_for_timeout(300); reached = set()
    for _ in range(14):
        page.keyboard.press('Tab'); href = page.evaluate("document.activeElement.getAttribute('href')")
        if href in ('/espace-client', '/espace-framatex'): reached.add(href)
    checks.append(('1440', 'accès de l\'en-tête atteints au clavier', reached == {'/espace-client', '/espace-framatex'}, sorted(reached)))
    checks.append(('1440', 'aucune erreur JavaScript', not errors, errors[:3]))
    context.close()
    if not video:
        return None
    target = out / 'defilement-1440.mp4'
    import subprocess
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '6', '-i', str(frames_dir / '%04d.jpg'),
                    '-vf', 'scale=1280:-2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '30', str(target)], check=True)
    shutil.rmtree(frames_dir, ignore_errors=True)
    return target


def run_mobile(browser, base, out, checks):
    context = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    page = context.new_page(); errors = []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.goto(base + '/', wait_until='networkidle'); page.wait_for_timeout(2500)
    page.screenshot(path=str(out / 'haut-390.png'))
    toggle = page.locator('[data-nav-toggle]'); toggle.tap()
    opened = toggle.get_attribute('aria-expanded') == 'true' and page.locator('#site-nav .access-btn').evaluate_all('els=>els.filter(e=>e.offsetParent).length') == 2
    page.screenshot(path=str(out / 'menu-390.png'))
    page.keyboard.press('Escape'); closed = toggle.get_attribute('aria-expanded') == 'false'
    checks.append(('390', 'menu mobile : ouverture au toucher, deux accès, fermeture par Échap', opened and closed, {'ouvert': opened, 'fermé': closed}))
    total = page.evaluate('document.documentElement.scrollHeight'); overflow = 0
    for y in range(0, total, 500):
        page.evaluate('y=>scrollTo(0,y)', y); page.wait_for_timeout(60)
        overflow = max(overflow, page.evaluate('document.documentElement.scrollWidth-innerWidth'))
    checks.append(('390', 'défilement complet sans débordement horizontal', overflow <= 0, overflow))
    page.locator('#espaces').scroll_into_view_if_needed(); page.wait_for_timeout(1500)
    boxes = [page.locator('.portal').nth(i).bounding_box() for i in range(2)]
    checks.append(('390', 'cartes empilées, boutons visibles', boxes[1]['y'] > boxes[0]['y'] + boxes[0]['height'] - 2 and page.locator('.portal-cta').nth(1).is_visible(), boxes))
    page.screenshot(path=str(out / 'espaces-390.png'))
    parallax = page.evaluate("getComputedStyle(document.querySelector('.hero-photo-inner')).transform")
    checks.append(('390', 'pas de parallaxe sur mobile', parallax == 'none', parallax))
    checks.append(('390', 'aucune erreur JavaScript', not errors, errors[:3]))
    context.close()


def run_reduced_and_nojs(browser, base, out, checks):
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    page = context.new_page(); page.goto(base + '/', wait_until='networkidle'); page.wait_for_timeout(300)
    names = page.locator('.hero-line > span').evaluate_all('els=>els.map(e=>getComputedStyle(e).animationName)')
    hidden = page.evaluate("[...document.querySelectorAll('.reveal, .portal, .hero-title')].filter(e=>getComputedStyle(e).opacity!=='1').length")
    page.evaluate('scrollTo(0, 420)'); page.wait_for_timeout(400)
    frozen = page.evaluate("getComputedStyle(document.querySelector('.hero-photo')).transform")
    checks.append(('1440 réduit', 'mouvement réduit : la photo du hero ne rétrécit pas', frozen == 'none', frozen))
    checks.append(('1440 réduit', 'mouvement réduit : titres sans animation, rien de masqué', all(n == 'none' for n in names) and hidden == 0, {'animations': names, 'masqués': hidden}))
    context.close()
    context = browser.new_context(viewport={'width': 1440, 'height': 900}, java_script_enabled=False)
    page = context.new_page(); page.goto(base + '/', wait_until='load'); page.wait_for_timeout(300)
    visible = page.evaluate("""() => ['.hero-title', '.hero-lead', '.portal', '.craft-card', '.service']
        .every(s => [...document.querySelectorAll(s)].every(e => getComputedStyle(e).opacity === '1' && getComputedStyle(e).visibility === 'visible'))""")
    links = page.locator('a[href="/espace-client"]').count() >= 2 and page.locator('a[href="/espace-framatex"]').count() >= 2
    page.screenshot(path=str(out / 'sans-js-1440.png'))
    checks.append(('1440 sans JS', 'sans JavaScript : contenu et accès visibles', visible and links, {'visible': visible, 'liens': links}))
    context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('data/landing-interactive'))
    parser.add_argument('--video', action='store_true', help='enregistre la vidéo du défilement réel (1440 px)')
    args = parser.parse_args()
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright
    checks = []
    with server(out) as base, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which('chromium') or shutil.which('google-chrome'), headless=True)
        try:
            video = run_desktop(browser, base, out, checks, args.video)
            run_mobile(browser, base, out, checks)
            run_reduced_and_nojs(browser, base, out, checks)
        finally:
            browser.close()
    if video:
        print('Vidéo :', video)
    report = [{'vue': v, 'contrôle': c, 'ok': bool(ok), 'détail': d} for v, c, ok, d in checks]
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    for r in report:
        print(('OK  ' if r['ok'] else 'ÉCHEC ') + f"[{r['vue']}] {r['contrôle']}" + ('' if r['ok'] else f" — {r['détail']}"))
    failed = [r for r in report if not r['ok']]
    print(f'{len(report) - len(failed)}/{len(report)} vérifications réussies.')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
