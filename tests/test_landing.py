"""Landing publique : « / » sert l'accueil, l'espace FRAMATEX reste accessible."""
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app

ROOT = Path(__file__).resolve().parents[1]


def _assert_security_headers(response):
    assert response.headers['cache-control'] == 'no-store'
    assert response.headers['x-frame-options'] == 'DENY'
    csp = response.headers['content-security-policy']
    assert "frame-ancestors 'none'" in csp and "script-src 'self'" in csp


def test_root_serves_public_landing_with_both_spaces():
    with TestClient(app) as client:
        home = client.get('/')
        assert home.status_code == 200
        _assert_security_headers(home)
        html = home.text
        assert 'Choisissez votre espace' in html
        assert 'href="/espace-framatex"' in html
        assert 'href="/espace-client"' in html
        assert '/assets/landing/landing-redirect.js' in html
        assert 'app.js' not in html


def test_framatex_space_serves_existing_internal_app():
    with TestClient(app) as client:
        page = client.get('/espace-framatex')
        assert page.status_code == 200
        _assert_security_headers(page)
        assert page.content == (ROOT / 'static/index.html').read_bytes()
        assert '/assets/app.js' in page.text


def test_client_space_entry_and_landing_assets_are_served():
    with TestClient(app) as client:
        page = client.get('/espace-client')
        assert page.status_code == 200
        _assert_security_headers(page)
        assert 'Espace Client' in page.text
        # Portail Client (static/client/), relié à /api/client/*.
        assert page.content == (ROOT / 'static/client/index.html').read_bytes()
        assert client.get('/assets/client/client.js').status_code == 200
        for asset in ('landing.css', 'landing.js', 'landing-redirect.js'):
            assert client.get(f'/assets/landing/{asset}').status_code == 200


def test_printed_qr_links_are_forwarded_to_framatex_space():
    script = (ROOT / 'static/landing/landing-redirect.js').read_text()
    assert "'/espace-framatex' + hash" in script
    assert '#\\/launch\\/' in script


def test_landing_motion_assets_are_versioned_and_not_cached():
    with TestClient(app) as client:
        html = client.get('/').text
        for name in ('landing.css', 'motion.css', 'landing.js'):
            path = f'/assets/landing/{name}?v=landing-premium-1'
            assert path in html
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers['cache-control'] == 'no-store'
            assert response.headers['content-type'].split(';')[0] == ('text/javascript' if name.endswith('.js') else 'text/css')
        # Hero validé (option B1) : courbe et liseré cyan en SVG, plus de trame décorative.
        assert 'class="hero-curve"' in html and 'class="hero-curve-line" pathLength="1"' in html
        assert 'hero-weave' not in html


def test_landing_premium_navigation_and_real_team_photo():
    with TestClient(app) as client:
        html = client.get('/').text
        landing_js = client.get('/assets/landing/landing.js?v=landing-premium-1').text
        landing_css = client.get('/assets/landing/landing.css?v=landing-premium-1').text
        # Keep the observed figure's geometry unclipped. Its photo is masked as a
        # child; otherwise IntersectionObserver reports a zero intersection ratio.
        assert '.team-media.reveal.is-pending picture' in landing_css
        assert '.team-media.reveal.is-pending { clip-path:' not in landing_css
        assert 'pendingReveals' in landing_js and 'revealVisibleOrPassed' in landing_js
        assert 'class="site-header" data-header' in html
        # Partenariat : les trois photographies officielles de la signature (11 février 2026), locales.
        assert 'data-carousel' in html and '11 février 2026' in html and 'partnership-carousel.js' in html
        for n in (1, 2, 3):
            for ext in ('avif', 'webp', 'jpg'):
                assert f'/assets/landing/partenariat-{n}.{ext}' in html
                assert client.get(f'/assets/landing/partenariat-{n}.{ext}').status_code == 200
        # « Notre solution » : table de coupe (framatex.net), hébergée localement en trois formats.
        for name in ('table-de-coupe-1200.avif', 'table-de-coupe-1200.webp', 'table-de-coupe-1200.jpg'):
            assert f'/assets/landing/savoir-faire/{name}' in html
            served = client.get(f'/assets/landing/savoir-faire/{name}')
            assert served.status_code == 200 and served.headers['content-type'].startswith('image/'), name
        assert 'Tailleur préparant une pièce de costume' in html
        # Hero sans boutons ni raccourcis (demande du porteur) : titre et sous-titre seuls.
        assert 'hero-actions' not in html and 'quick-card' not in html
        css = client.get('/assets/landing/landing.css?v=landing-premium-1').text
        assert '--landing-serif' in css
        assert '.site-header {\n  position: sticky; top: 0; z-index: 50;\n  background: var(--navy);' in css


def test_landing_folder_3d_scene_is_local_lazy_and_has_static_fallback():
    with TestClient(app) as client:
        html = client.get('/').text
        assert 'data-folder3d' in html and 'folder3d-loader.js' in html
        assert 'class="fd3-static"' in html and 'plateforme-accueil.jpg' in html      # alternative statique
        assert 'three.module' not in html                                           # chargement différé
        loader = client.get('/assets/landing/folder3d-loader.js').text
        assert 'prefers-reduced-motion' in loader and 'webgl' in loader and "import('/assets/landing/folder3d.js" in loader
        for path in ('/assets/landing/folder3d.js', '/assets/landing/vendor/three.module.min.js',
                     '/assets/landing/plateforme-accueil.webp', '/assets/landing/vendor/THREE-LICENSE.txt'):
            assert client.get(path).status_code == 200, path


def test_landing_savoir_faire_figures_and_services():
    with TestClient(app) as client:
        html = client.get('/').text
        # Menu « Savoir-faire » -> la section des huit familles de produits (et non la chaîne de valeur).
        assert '<a href="#savoir-faire">' in html and '<span>Savoir-faire</span>' in html and 'id="savoir-faire"' in html
        assert 'id="chaine-de-valeur"' in html
        for slug in ('costumes', 'chemises', 'manteaux', 'pantalons', 'vetements-professionnels', 'gilets',
                     'bermudas', 'maillots-de-bain'):
            for ext in ('avif', 'webp', 'jpg'):
                assert f'/assets/landing/savoir-faire/{slug}-400.{ext}' in html
            assert client.get(f'/assets/landing/savoir-faire/{slug}-720.avif').status_code == 200
        assert html.count('class="craft-card"') == 8 and html.count('loading="lazy"') >= 8
        # Chiffres publiés par framatex.net ; aucune revendication de rang.
        for value in ('data-count="35"', 'data-count="7"', 'data-count="27"', 'data-count="1500"'):
            assert value in html
        assert 'data-bg-lazy' in html and 'N°1' not in html and 'leader' not in html.lower()
        # Six services en accordéon natif (clavier) et bandeau de gamme.
        assert html.count('<details class="service"') == 6 and '<summary>' in html
        assert 'Maillots de bain</span>' in html and 'marquee-range' in html
        css = client.get('/assets/landing/landing.css?v=landing-premium-1').text
        assert 'prefers-reduced-motion: no-preference' in css and 'background-attachment: fixed' in css
        assert 'image-set(' in css and 'Source Serif 4' not in css   # police servie par tokens.css


def test_landing_header_hero_and_portals_validated_options():
    with TestClient(app) as client:
        html = client.get('/').text
        # En-tête deux niveaux (A1) : implantations, contact institutionnel, logo officiel, deux accès.
        assert 'Villeneuve-d’Ascq</span>' in html and 'Casablanca</span>' in html and 'mailto:contact@framatex.net' in html
        assert 'tel:+33681751350' in html and 'class="brand-tag"' in html
        for icon in ('folder-open', 'scissors', 'users-three', 'handshake', 'phone', 'lock-simple'):
            assert f'landing-sprite.svg#ph-{icon}' in html
        assert '/assets/brand/logo-framatex-plaque-240.webp' in html and 'data-scrollspy' in html
        assert 'class="access-btn access-btn-outline" href="/espace-client"' in html
        assert 'class="access-btn access-btn-solid" href="/espace-framatex"' in html
        # Hero : textes validés, photographie d'origine conservée et prioritaire.
        for text in ('Vos commandes.', 'Vos documents.', 'Un seul espace.',
                     'Le portail de suivi des commandes et des échanges documentaires de FRAMATEX.'):
            assert text in html
        # Photographie officielle framatex.net (costume) à la place du portrait, prioritaire.
        assert 'hero-costume-1600.jpg' in html and 'hero-textile-woman' not in html and 'fetchpriority="high"' in html
        # Deux cartes d'espace côte à côte, sans inclinaison 3D, icônes Phosphor locales.
        assert html.count('<article class="portal portal-') == 2 and 'data-tilt' not in html
        assert 'Gérez vos demandes et vos échanges documentaires.' in html
        assert 'Pilotez les commandes et gérez le dossier jaune.' in html
        for icon in ('briefcase', 'building-office', 'check-circle'):
            assert f'landing-sprite.svg#ph-{icon}' in html
        sprite = client.get('/assets/brand/icons/landing-sprite.svg')
        assert sprite.status_code == 200 and 'id="ph-building-office"' in sprite.text
        css = client.get('/assets/landing/landing.css?v=landing-premium-1').text
        assert 'prefers-reduced-motion: reduce' in css and '.lp.is-ready .hero-line > span' in css
        # Effets de rétrécissement au défilement : hero (ordinateur) et images des sections.
        assert html.count('data-zoom') == 4 and '--hero-progress' in css and 'var(--zoom, 1)' in css
