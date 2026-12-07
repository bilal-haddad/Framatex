'use strict';
// Historique du navigateur pour l'Espace FRAMATEX (chargé en dernier, après toutes les surcharges de
// navigate/openLaunch). Chaque écran principal reçoit une adresse :
//   #/vue/<vue>       tableau de bord, commandes, notifications…
//   #/launch/<uuid>   Dossier Jaune (ancien format des étiquettes, toujours accepté)
//   #/passport/<uuid> passeport mobile ouvert par le QR
// - le bouton retour du téléphone ou du navigateur revient à l'écran précédent de l'application ;
// - un second QR scanné dans un onglet déjà ouvert (changement d'ancre) ouvre bien le nouveau dossier ;
// - l'adresse ne donne aucun droit : chaque écran reste chargé par l'API, avec les contrôles serveur.
(function () {
  let routing = false;            // vrai pendant qu'un retour/avance ou un changement d'ancre est rejoué
  let current = window.location.hash || '';
  let depth = 0;                  // écrans empilés par l'application dans cet onglet
  let hadSession = false;         // une session a été ouverte dans cet onglet

  function record(hash) {
    hadSession = true;
    if (routing || !hash || hash === window.location.hash) { current = window.location.hash; return; }
    if (!window.location.hash || window.location.hash === '#' || window.location.hash === '#/') {
      window.history.replaceState({ fx: hash, depth }, '', hash);
    } else {
      depth += 1;
      window.history.pushState({ fx: hash, depth }, '', hash);
    }
    current = hash;
  }

  const baseNavigate = navigate;
  navigate = async function (view, ...rest) {
    const result = await baseNavigate(view, ...rest);
    if (state.me && typeof view === 'string' && /^[a-z-]{2,30}$/.test(view)) record('#/vue/' + view);
    return result;
  };
  const baseOpenLaunch = openLaunch;
  openLaunch = async function (id, ...rest) {
    const result = await baseOpenLaunch(id, ...rest);
    if (state.me && typeof id === 'string') record('#/launch/' + id);
    return result;
  };
  const basePassport = paperOrderPassport;
  paperOrderPassport = async function (id, ...rest) {
    const result = await basePassport(id, ...rest);
    if (state.me && typeof id === 'string') record('#/passport/' + id);
    return result;
  };

  // Déconnexion (ou session expirée) : l'écran du compte précédent ne doit pas être rouvert à la
  // connexion suivante, éventuellement par un autre utilisateur. Un lien QR ouvert avant toute session
  // (page chargée sans session) reste conservé pour y revenir après connexion.
  const baseRenderLogin = renderLogin;
  renderLogin = function (...args) {
    if (hadSession && window.location.hash) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    hadSession = false;
    depth = 0;
    current = '';
    return baseRenderLogin.apply(this, args);
  };

  // Retour explicite (bouton ← du passeport) : écran précédent s'il existe, sinon liste des commandes.
  window.fxGoBack = function () {
    if (depth > 0) window.history.back(); else navigate('launches');
  };

  async function route() {
    const hash = window.location.hash || '';
    if (hash === current || !state.me) { current = hash; return; }
    current = hash;
    routing = true;
    try {
      if (typeof closeModal === 'function' && overlay && overlay.innerHTML) closeModal();
      if (!hash || hash === '#' || hash === '#/') await navigate('home');
      else if (!(await paperOpenDeepLink())) await navigate('home');
    } finally {
      routing = false;
      current = window.location.hash || '';
    }
  }

  window.addEventListener('popstate', (event) => {
    depth = Math.max(0, event.state && typeof event.state.depth === 'number' ? event.state.depth : depth - 1);
    route();
  });
  // Ancre modifiée sans passer par l'historique (QR scanné dans un onglet déjà ouvert, lien collé).
  window.addEventListener('hashchange', () => { route(); });
})();
