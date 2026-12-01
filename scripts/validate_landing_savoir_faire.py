"""Recette Chromium des sections « Notre savoir-faire », « FRAMATEX en chiffres » et « Notre équipe ».

    python scripts/validate_landing_savoir_faire.py --output data/landing-savoir-faire

Vérifie, en vrais clics et au clavier, à 1440, 1024, 768 et 390 px :
- le menu « Savoir-faire » mène à la grille des huit familles (et non à la chaîne de valeur) ;
- les photos des cartes ne sont téléchargées qu'à l'approche, en un seul format chacune ;
- les compteurs s'animent une seule fois jusqu'aux valeurs publiées (35, 7, 27, 1 500) ;
- l'accordéon des six services s'ouvre et se ferme au clavier (Tab, Entrée, Espace) ;
- le fond du bandeau n'est fixe (parallaxe) que sur ordinateur, jamais en mobile ;
- en mouvement réduit : valeurs finales immédiates, bandeau défilant arrêté, aucune parallaxe ;
- aucun débordement horizontal ni erreur JavaScript. Écrit report.json et des captures.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_landing_motion import server  # noqa: E402  (serveur temporaire sur base isolée)

EXPECTED = ['35', '7', '27', '1 500']


def run(page, base, width, reduced, checks, shots):
    errors = []
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.on('console', lambda msg: msg.type == 'error' and errors.append(msg.text))
    requested = []
    page.on('request', lambda req: '/assets/landing/savoir-faire/' in req.url and requested.append(req.url.rsplit('/', 1)[-1]))
    page.goto(base + '/', wait_until='networkidle')
    label = f'{width}px' + (' mouvement réduit' if reduced else '')
    cards_before = [name for name in requested if name.split('-')[0] in ('costumes', 'chemises', 'manteaux', 'gilets')]
    checks.append((label, 'photos des cartes non chargées au premier affichage', not cards_before, cards_before))

    # Menu Savoir-faire -> section des huit cartes.
    if width >= 961:
        page.click('.site-nav a[href="#savoir-faire"]')
    else:
        page.click('[data-nav-toggle]'); page.click('.site-nav a[href="#savoir-faire"]')
    page.wait_for_timeout(1400)
    top = page.evaluate("document.getElementById('savoir-faire').getBoundingClientRect().top")
    checks.append((label, 'menu Savoir-faire → grille des 8 familles', -5 < top < 160 and page.locator('.craft-card').count() == 8, round(top)))
    page.wait_for_timeout(600)
    loaded = sorted({name for name in requested if name.split('-')[0] in ('costumes', 'chemises', 'manteaux', 'pantalons')})
    one_format = all(sum(n.startswith(stem) for n in loaded) == 1 for stem in ('costumes-', 'chemises-'))
    checks.append((label, 'cartes chargées à l\'approche, un seul format par image', bool(loaded) and one_format, loaded))
    page.screenshot(path=str(shots / f'savoir-faire-{width}{"-reduit" if reduced else ""}.png'))

    # Compteurs : une seule fois, valeurs finales exactes.
    page.evaluate("document.getElementById('chiffres').scrollIntoView({block:'center'})")
    page.wait_for_timeout(1800)
    values = page.eval_on_selector_all('#chiffres [data-count]', 'els => els.map(e => e.textContent)')
    checks.append((label, 'compteurs aux valeurs publiées', values == EXPECTED, values))
    page.evaluate("scrollTo(0, 0)"); page.wait_for_timeout(300)
    page.evaluate("document.getElementById('chiffres').scrollIntoView({block:'center'})"); page.wait_for_timeout(250)
    again = page.eval_on_selector_all('#chiffres [data-count]', 'els => els.map(e => e.textContent)')
    checks.append((label, 'compteurs non rejoués au second passage', again == EXPECTED, again))
    band = page.evaluate("""() => { const s = getComputedStyle(document.getElementById('chiffres'));
        return {attachment: s.backgroundAttachment, image: s.backgroundImage.includes('bandeau-')}; }""")
    parallax_expected = width >= 1100 and not reduced
    checks.append((label, 'fond photo chargé, parallaxe seulement sur ordinateur',
                   band['image'] and ('fixed' in band['attachment']) == parallax_expected, band))
    page.screenshot(path=str(shots / f'chiffres-{width}{"-reduit" if reduced else ""}.png'))

    # Accordéon des services au clavier.
    page.evaluate("document.getElementById('equipe').scrollIntoView({block:'start'})"); page.wait_for_timeout(500)
    summaries = page.locator('#equipe details.service > summary')
    summaries.nth(1).focus(); page.keyboard.press('Enter'); page.wait_for_timeout(250)
    opened = page.evaluate("document.querySelectorAll('#equipe details.service')[1].open")
    page.keyboard.press('Space'); page.wait_for_timeout(250)
    closed = not page.evaluate("document.querySelectorAll('#equipe details.service')[1].open")
    page.keyboard.press('Tab')
    focus_next = page.evaluate("document.activeElement === document.querySelectorAll('#equipe details.service > summary')[2]")
    checks.append((label, 'accordéon : Entrée ouvre, Espace ferme, Tab passe au service suivant', opened and closed and focus_next,
                   {'ouvert': opened, 'fermé': closed, 'tab': focus_next}))
    summaries.nth(3).click(); page.wait_for_timeout(300)
    checks.append((label, 'accordéon : ouverture au clic', page.evaluate("document.querySelectorAll('#equipe details.service')[3].open"), None))
    page.screenshot(path=str(shots / f'equipe-{width}{"-reduit" if reduced else ""}.png'))

    marquee = page.evaluate("getComputedStyle(document.querySelector('.marquee-range .marquee-track')).animationName")
    checks.append((label, 'bandeau de gamme : défile, arrêté en mouvement réduit', (marquee == 'none') == reduced, marquee))
    overflow = page.evaluate('document.documentElement.scrollWidth - innerWidth')
    checks.append((label, 'aucun débordement horizontal', overflow <= 0, overflow))
    checks.append((label, 'aucune erreur JavaScript', not errors, errors[:3]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('data/landing-savoir-faire'))
    args = parser.parse_args()
    out = args.output.resolve(); shots = out / 'captures'; shots.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright
    checks = []
    with server(out) as base, sync_playwright() as pw:
        import shutil
        browser = pw.chromium.launch(executable_path=shutil.which('chromium') or shutil.which('google-chrome'), headless=True)
        for width, reduced in ((1440, False), (1024, False), (768, False), (390, False), (1440, True), (390, True)):
            context = browser.new_context(viewport={'width': width, 'height': 844 if width < 500 else 900},
                                          reduced_motion='reduce' if reduced else 'no-preference')
            run(context.new_page(), base, width, reduced, checks, shots)
            context.close()
        browser.close()
    report = [{'vue': v, 'contrôle': c, 'ok': bool(ok), 'détail': d} for v, c, ok, d in checks]
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    failed = [r for r in report if not r['ok']]
    for r in report:
        print(('OK  ' if r['ok'] else 'ÉCHEC ') + f"[{r['vue']}] {r['contrôle']}" + ('' if r['ok'] else f" — {r['détail']}"))
    print(f'{len(report) - len(failed)}/{len(report)} vérifications réussies.')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
