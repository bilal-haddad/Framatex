/* Tableau de bord FRAMATEX : ce qui manque, ce qui attend une décision, et où cliquer.
   Ordre : indicateurs → actions prioritaires → documents manquants → complétude
   des dossiers → alertes → activité récente. Chaque ligne de document manquant
   ouvre le dossier, le bon sous-dossier et la bonne ligne de checklist. */

const DASH_FOLDERS = ['jaune', 'rose', 'bleu', 'vert'];
const DASH_KPIS = {
  dossiers: [['active_launches', 'Dossiers actifs'], ['complete_launches', 'Dossiers complets'], ['incomplete_launches', 'Dossiers incomplets']],
  todo: [['missing_documents', 'Documents manquants'], ['pending_documents', 'Documents à valider'], ['identification_documents', 'Types à vérifier'], ['duplicate_documents', 'Doublons à examiner'],
    ['alerts', 'Alertes à traiter'], ['inconsistencies', 'Incohérences détectées'], ['unacknowledged_changes', 'Modifications à examiner']],
};
const DASH_PAGE = 8;

OPS_AUDIT_LABELS['client.order_request.launch_created'] = 'Dossier Jaune créé depuis une demande Client';

function dashKpi([key, label], k, attention) {
  return `<button class="ops-kpi dash-kpi ${attention && k[key] ? 'attention' : ''}" data-ops-kpi="${key}"><strong>${e(k[key] ?? 0)}</strong><span>${e(label)}</span></button>`;
}

// Trois listes, un seul tableau : pièces manquantes, en validation, doublons non examinés.
const DASH_STATES = [
  ['missing', 'Manquants', 'missing_documents', 'missing'],
  ['pending', 'En validation', 'pending_validation_documents', 'pending_validation'],
  ['identification', 'Types à vérifier', 'identification_documents', 'to_verify'],
  ['duplicate', 'Doublons', 'duplicate_documents', 'duplicate'],
];

function dashList(report, key = state.dashState || 'missing') {
  const [, , field] = DASH_STATES.find(([k]) => k === key) || DASH_STATES[0];
  return report[field] || [];
}

function dashMissingRows(report) {
  const filter = state.dashFilter || 'all';
  const rows = dashList(report).filter(row => filter === 'all' || row.folder === filter);
  const shown = state.dashShowAll ? rows : rows.slice(0, DASH_PAGE);
  return {rows, shown};
}

function dashRowDetail(row, key) {
  if (key === 'duplicate') {
    const others = (row.documents || []).filter(d => d.document_id !== row.document_id);
    return `${row.documents?.length || 2} pièces identiques${others[0] ? ` · avec « ${e(others[0].title)} »${others[0].folder !== row.folder ? ` (${e(DJ_FOLDERS[others[0].folder]?.name || others[0].folder)})` : ''}` : ''}`;
  }
  if (key === 'pending') return `Déposée · validation requise${row.documents?.[0] ? ` · V${row.documents[0].version}` : ''}`;
  if (key === 'identification') return `Fichier déposé${row.documents?.[0] ? ` · V${row.documents[0].version}` : ''}`;
  return row.required === false ? 'Pièce facultative' : 'Pièce obligatoire absente';
}

function dashMissingTable(report) {
  const key = state.dashState || 'missing';
  const [, label, , status] = DASH_STATES.find(([k]) => k === key) || DASH_STATES[0];
  const {rows, shown} = dashMissingRows(report);
  if (!rows.length) {
    const any = dashList(report).length;
    const empty = {missing: 'Aucune pièce obligatoire manquante.', pending: 'Aucune pièce en attente de validation.', duplicate: 'Aucun doublon à examiner.', identification: 'Aucun type documentaire à vérifier.'}[key];
    return opsEmpty(any ? 'Rien à traiter dans ce sous-dossier.' : empty);
  }
  const body = shown.map(row => {
    const rowStatus = key === 'identification' ? row.status : status;
    const meta = DJ_FOLDERS[row.folder] || {name: row.folder};
    const target = key === 'duplicate' ? {...row, row_document: row.document_id, document_id: undefined} : row;
    const tone = DJ_STATES[rowStatus][1];
    return `<tr class="dj-row is-${tone} dash-row" data-dash-row data-state="${rowStatus}">
      <td data-label="Sous-dossier"><span class="dash-folder"><span class="dj-dot is-${e(row.folder)}" aria-hidden="true"></span>${DJ_FOLDERS[row.folder] ? djFolderTitle(row.folder) : e(meta.name)}</span></td>
      <td data-label="Document"><strong>${e(row.title)}</strong><small>${dashRowDetail(row, key)}</small></td>
      <td data-label="Commande / dossier"><strong class="dash-ref">${e(row.order_ref || row.launch_name)}</strong><small>${e(row.article || row.launch_name)}</small></td>
      <td data-label="Client">${e(row.client_name || '—')}</td>
      <td data-label="État">${djStatePill(rowStatus)}</td>
      <td class="dj-action" data-label="Action"><span class="dj-action-group"><button class="secondary tiny" data-ops-target="${opsTargetData(target)}" aria-label="Ouvrir ${e(row.title)} · ${e(row.order_ref || row.launch_name)}">${key === 'duplicate' ? 'Examiner' : 'Ouvrir'} ${icon('arrow')}</button></span></td></tr>`;
  }).join('');
  const more = rows.length > shown.length
    ? `<button class="link dash-more" id="dash-more">Afficher les ${rows.length - shown.length} autres pièces</button>` : '';
  return `<div class="dj-table-wrap"><table class="dj-checklist dash-table dash-missing-table"><caption class="sr-only">Documents à traiter · ${e(label)}</caption>
    <colgroup><col class="dash-c-folder"><col class="dash-c-doc"><col class="dash-c-ref"><col class="dash-c-client"><col class="dash-c-state"><col class="dash-c-act"></colgroup>
    <thead><tr><th scope="col">Sous-dossier</th><th scope="col">Document</th><th scope="col">Commande / dossier</th><th scope="col">Client</th><th scope="col">État</th><th scope="col"><span class="sr-only">Action</span></th></tr></thead>
    <tbody>${body}</tbody></table></div>${more}`;
}

function dashFilters(report) {
  const list = dashList(report);
  const filter = state.dashFilter || 'all';
  const count = slug => list.filter(row => row.folder === slug).length;
  const tone = (DASH_STATES.find(([k]) => k === (state.dashState || 'missing')) || DASH_STATES[0])[3];
  return [['all', 'Tous', list.length], ...DASH_FOLDERS.map(slug => [slug, DJ_FOLDERS[slug].name, count(slug)])]
    .map(([key, label, n]) => `<button class="dj-chip" aria-pressed="${filter === key}" data-dash-filter="${key}">${key !== 'all' ? `<span class="dj-dot is-${key}" aria-hidden="true"></span>` : ''}${e(label)}<span class="dj-badge ${n ? 'is-' + DJ_STATES[tone][1] : ''}">${n}</span></button>`).join('');
}

function dashMissingPanel(report, scoped = false) {
  const key = state.dashState || 'missing';
  const segments = DASH_STATES.map(([k, label, field, status]) => {
    const n = (report[field] || []).length;
    return `<button class="dash-state-tab is-${DJ_STATES[status][1]}" role="tab" aria-selected="${k === key}" data-dash-state="${k}">
      <strong data-count-to="${n}">${n}</strong><span>${e(label)}</span></button>`;
  }).join('');
  return `<section class="ops-panel dash-panel ops-missing" id="ops-missing" aria-labelledby="dash-missing-title">
      <div class="dash-panel-head"><div><h2 id="dash-missing-title">Documents à traiter</h2>
        <p>${scoped ? 'Pièces de cette commande. Ouvrez une ligne pour accéder à sa checklist.' : 'Pièces des dossiers actifs. Ouvrez une ligne pour accéder à sa checklist.'}</p></div></div>
      <div class="dash-states" role="tablist" aria-label="État des documents">${segments}</div>
      <div class="dj-subnav dash-filters" role="group" aria-label="Filtrer par sous-dossier" id="dash-filters">${dashFilters(report)}</div>
      <div id="dash-missing-body">${dashMissingTable(report)}</div>
    </section>`;
}

function dashCompletionTable(report) {
  const missingBy = {};
  for (const row of report.missing_documents) missingBy[row.launch_id] = (missingBy[row.launch_id] || 0) + 1;
  const rank = {incomplete: 0, partial: 1, unconfigured: 2, complete: 3};
  const launches = [...report.launches].filter(row => row.status !== 'Clôturé')
    .sort((a, b) => (rank[a.completion.state] ?? 9) - (rank[b.completion.state] ?? 9) || (missingBy[b.id] || 0) - (missingBy[a.id] || 0));
  if (!launches.length) return opsEmpty('Aucun dossier actif.');
  return `<div class="dj-table-wrap"><table class="dj-checklist dash-table dash-completion"><caption class="sr-only">Complétude des dossiers</caption>
    <colgroup><col class="dash-c-ref"><col class="dash-c-client"><col class="dash-c-phase"><col class="dash-c-bar"><col class="dash-c-miss"><col class="dash-c-act"></colgroup>
    <thead><tr><th scope="col">Commande / article</th><th scope="col">Client</th><th scope="col">Étape</th><th scope="col">Complétude</th><th scope="col">Manquants</th><th scope="col"><span class="sr-only">Action</span></th></tr></thead>
    <tbody>${launches.map(row => {
      const c = row.completion, n = missingBy[row.id] || 0;
      const tone = c.state === 'complete' ? 'ok' : c.state === 'incomplete' ? 'missing' : 'idle';
      const figure = c.percent !== null && c.percent !== undefined
        ? `<span class="dash-progress"><span class="dj-bar"><span style="width:${c.percent}%"></span></span><small>${c.present_due}/${c.due_count}</small></span>` : '';
      return `<tr class="dj-row dash-row" data-dash-row>
        <td data-label="Commande / article"><strong class="dash-ref">${e(row.order_ref || row.name)}</strong><small>${e(row.article || row.name)}</small></td>
        <td data-label="Client">${e(row.client_name || '—')}</td>
        <td data-label="Étape">${row.profile_name ? e(phaseLabel(row.phase)) : '<span class="dj-muted">Sans checklist</span>'}</td>
        <td data-label="Complétude"><span class="dash-completion-cell"><span class="dj-state is-${tone}">${e(OPS_STATES[c.state] || c.state)}</span>${figure}</span></td>
        <td data-label="Manquants">${n ? `<span class="dash-miss">${n}</span>` : '<span class="dj-muted">0</span>'}</td>
        <td class="dj-action" data-label="Action"><span class="dj-action-group"><button class="secondary tiny" data-ops-target="${opsTargetData({launch_id: row.id})}" aria-label="Ouvrir le dossier ${e(row.order_ref || row.name)}">Ouvrir</button></span></td></tr>`;
    }).join('')}</tbody></table></div>`;
}

function dashActivity(report) {
  const items = report.activity.slice(0, 7);
  if (!items.length) return opsEmpty('Aucune activité visible.');
  return `<ol class="dash-activity">${items.map(row => `<li>
      <time datetime="${e(row.occurred_at)}">${niceDate(row.occurred_at)}</time>
      <div><strong>${e(opsAuditLabel(row.action))}</strong><span>${e(row.document_title || row.launch_name || '—')} · ${e(row.actor)}</span></div></li>`).join('')}</ol>`;
}

function dashConcerns(report) {
  const rows = report.launches.filter(row => row.alerts);
  if (!rows.length) return opsEmpty('Aucune alerte ouverte.');
  return rows.map(row => {
    const parts = [row.inconsistencies.length ? `${row.inconsistencies.length} incohérence${row.inconsistencies.length > 1 ? 's' : ''}` : '',
      row.unacknowledged_changes ? `${row.unacknowledged_changes} modification${row.unacknowledged_changes > 1 ? 's' : ''} à examiner` : ''].filter(Boolean).join(' · ');
    return `<button class="ops-link-row" data-ops-target="${opsTargetData({launch_id: row.id, area: row.inconsistencies.length ? 'quality' : 'workflow'})}">
      <span><strong>${e(row.order_ref || row.name)}</strong><small>${e(row.client_name || '')}${row.client_name ? ' · ' : ''}${e(parts)}</small></span>
      <span class="ops-pill warn">${row.alerts}</span>${icon('arrow')}</button>`;
  }).join('');
}

function dashPeriodLabel(period) {
  if (!period?.start) return '';
  return new Date(`${period.start}T12:00:00`).toLocaleDateString('fr-FR', {month: 'long', year: 'numeric'});
}

function dashPeriodPicker(period) {
  const selectedMonth = Number(period?.month || (new Date().getMonth() + 1));
  const selectedYear = Number(period?.year || new Date().getFullYear());
  const months = Array.from({length: 12}, (_, index) => {
    const value = index + 1;
    const label = new Date(2020, index, 1).toLocaleDateString('fr-FR', {month: 'long'});
    return `<option value="${value}" ${value === selectedMonth ? 'selected' : ''}>${e(label.charAt(0).toUpperCase() + label.slice(1))}</option>`;
  }).join('');
  const years = Array.from({length: 7}, (_, index) => selectedYear - 3 + index)
    .map(value => `<option value="${value}" ${value === selectedYear ? 'selected' : ''}>${value}</option>`).join('');
  return `<form id="dash-period-form" class="ops-panel dash-period-picker" aria-label="Période du tableau de bord">
    <div class="field"><label for="dash-period-month">Mois</label><select id="dash-period-month" name="month">${months}</select></div>
    <div class="field"><label for="dash-period-year">Année</label><select id="dash-period-year" name="year">${years}</select></div>
    <button type="submit" class="secondary">Afficher la période</button>
  </form>`;
}

function dashCarryoverTable(report) {
  const rows = report.carryover_launches || [];
  if (!rows.length) return opsEmpty('Aucune commande antérieure active ou nécessitant une intervention.');
  return `<div class="dj-table-wrap"><table class="dj-checklist dash-table dash-completion"><caption class="sr-only">Suivi des commandes antérieures actives</caption>
    <thead><tr><th>Commande / article</th><th>Client</th><th>État</th><th>Complétude</th><th>Alertes</th><th><span class="sr-only">Action</span></th></tr></thead>
    <tbody>${rows.map(row => {
      const c = row.completion || {};
      const tone = c.state === 'complete' ? 'ok' : c.state === 'incomplete' ? 'missing' : 'idle';
      return `<tr class="dj-row dash-row"><td data-label="Commande / article"><strong class="dash-ref">${e(row.order_ref || row.name)}</strong><small>${e(row.article || row.name)}</small></td>
        <td data-label="Client">${e(row.client_name || '—')}</td><td data-label="État">${statusTag(row.status)}</td>
        <td data-label="Complétude"><span class="dj-state is-${tone}">${e(OPS_STATES[c.state] || c.state || '—')}</span></td>
        <td data-label="Alertes">${e(row.alerts || 0)}</td><td class="dj-action" data-label="Action"><button class="secondary tiny" data-ops-target="${opsTargetData({launch_id: row.id})}">Ouvrir</button></td></tr>`;
    }).join('')}</tbody></table></div>
    ${report.carryover_total > rows.length ? `<p class="dash-note">${report.carryover_total - rows.length} autre(s) commande(s) restent suivie(s) selon vos habilitations.</p>` : ''}`;
}

async function dashboardHome(month = null, year = null) {
  const query = month && year ? `?month=${encodeURIComponent(month)}&year=${encodeURIComponent(year)}` : '';
  const report = await api('/api/workspace/dashboard' + query);
  state.view = 'home'; state.operationsDashboard = report; state.priorities = report.priorities;
  const k = report.kpis;
  const today = new Date().toLocaleDateString('fr-FR', {weekday: 'long', day: 'numeric', month: 'long'});
  const unconfigured = k.unconfigured_launches || k.partial_launches
    ? `<p class="dash-note">${k.unconfigured_launches ? `${k.unconfigured_launches} dossier(s) sans checklist` : ''}${k.unconfigured_launches && k.partial_launches ? ' · ' : ''}${k.partial_launches ? `${k.partial_launches} bilan(s) partiel(s) selon vos accès` : ''} : ils ne sont jamais comptés comme complets.</p>` : '';
  const priorities = report.priorities.items.slice(0, 6);
  // Chaque arrivée sur le tableau de bord repart des pièces manquantes, tous sous-dossiers.
  state.dashState = 'missing'; state.dashFilter = 'all'; state.dashShowAll = false;
  mount(`<div class="dj dj-dash">
    ${opsHeading('Tableau de bord', `${dashPeriodLabel(report.period) || today} · ${k.active_launches} dossier${k.active_launches > 1 ? 's' : ''} actif${k.active_launches > 1 ? 's' : ''}`,
      can('launch.create') ? `<button class="primary" id="ops-create">${icon('plus')} Nouveau dossier</button>` : '')}
    ${dashPeriodPicker(report.period)}
    ${report.launches.length ? `<form id="dash-select-order" class="ops-panel dj-order-select"><div class="field"><label for="dash-order">Tableau de bord par commande</label><select id="dash-order" required><option value="">Sélectionnez une commande</option>${report.launches.map(row => `<option value="${e(row.id)}">${e(row.order_ref || row.name)}${row.client_name ? ' · ' + e(row.client_name) : ''}</option>`).join('')}</select></div><button type="submit" class="primary">Afficher</button></form>` : ''}
    <section class="dash-kpis" aria-label="Indicateurs">
      <div class="dash-kpi-group"><p class="dj-label">Dossiers</p><div class="dash-kpi-row">${DASH_KPIS.dossiers.map(m => dashKpi(m, k, false)).join('')}</div></div>
      <div class="dash-kpi-group is-todo"><p class="dj-label">À traiter</p><div class="dash-kpi-row">${DASH_KPIS.todo.map(m => dashKpi(m, k, true)).join('')}</div></div>
    </section>
    ${unconfigured}
    <section class="ops-panel dash-panel" id="ops-priorities" aria-labelledby="dash-priorities-title">
      <div class="dash-panel-head"><div><h2 id="dash-priorities-title">Actions prioritaires</h2><p>Pièces à déposer, validations et vérifications qui vous concernent.</p></div>
        <button class="link" data-view="actions">Tout voir (${report.priorities.total})</button></div>
      <div class="dash-actions">${priorities.map(opsAction).join('') || opsEmpty('Aucune action prioritaire pour vos habilitations.')}</div>
    </section>
    ${dashMissingPanel(report)}
    <section class="ops-panel dash-panel" aria-labelledby="dash-completion-title">
      <div class="dash-panel-head"><div><h2 id="dash-completion-title">Complétude des dossiers</h2><p>Les dossiers incomplets d’abord.</p></div>
        <button class="link" data-view="launches">Commandes et lancements</button></div>
      ${dashCompletionTable(report)}
    </section>
    ${(report.carryover_total || 0) ? `<section class="ops-panel dash-panel" id="dash-carryover" aria-labelledby="dash-carryover-title">
      <div class="dash-panel-head"><div><h2 id="dash-carryover-title">Suivi des commandes antérieures</h2><p>Commandes des périodes précédentes encore actives, bloquées ou nécessitant une intervention.</p></div></div>
      ${dashCarryoverTable(report)}</section>` : ''}
    <div class="dash-grid">
      <section class="ops-panel dash-panel" id="ops-concerns" aria-labelledby="dash-concerns-title">
        <div class="dash-panel-head"><div><h2 id="dash-concerns-title">Alertes importantes</h2><p>Incohérences et changements à examiner.</p></div></div>
        ${dashConcerns(report)}
      </section>
      <section class="ops-panel dash-panel" aria-labelledby="dash-activity-title">
        <div class="dash-panel-head"><div><h2 id="dash-activity-title">Activité récente</h2></div>${can('audit.read') ? '<button class="link" data-view="audit">Historique complet</button>' : ''}</div>
        ${dashActivity(report)}
      </section>
    </div></div>`, 'Tableau de bord');
  dashBind(report);
  app.querySelector('#dash-period-form')?.addEventListener('submit', event => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    dashboardHome(Number(form.get('month')), Number(form.get('year'))).catch(showErr);
  });
  app.querySelector('#dash-select-order')?.addEventListener('submit', event => {
    event.preventDefault();
    orderDashboard(app.querySelector('#dash-order').value).catch(showErr);
  });
}

async function orderDashboard(id) {
  const report = await api(`/api/launches/${encodeURIComponent(id)}/dashboard`);
  const order = report.launches[0];
  state.view = 'detail';
  state.dashState = 'missing'; state.dashFilter = 'all'; state.dashShowAll = false;
  const metrics = [['deposited_documents', 'Documents déposés'], ...DASH_KPIS.todo];
  const rows = report.priorities.items;
  const alerts = rows.filter(item => !['missing', 'validation', 'identification'].includes(item.kind));
  const targetActivity = report.activity.map(item => `<li><time datetime="${e(item.occurred_at)}">${niceDate(item.occurred_at)}</time><div>${item.document_id ? `<button class="link" data-ops-target="${opsTargetData(item)}">${e(opsAuditLabel(item.action))} · ${e(item.document_title)}</button>` : `<strong>${e(opsAuditLabel(item.action))}</strong>`}<span>${e(item.actor)}</span></div></li>`).join('');
  mount(`<div class="dj dj-dash">
    <nav class="dj-crumb" aria-label="Fil d’Ariane"><button class="link" data-view="home">Tableau de bord général</button><span aria-hidden="true">›</span><span aria-current="page">${e(order.order_ref || order.name)}</span></nav>
    ${opsHeading('Tableau de bord de la commande', order.order_ref || order.name, '<button class="primary" id="dj-dashboard-folders">Ouvrir les sous-dossiers</button>')}
    <section class="dj-summary" aria-label="Commande sélectionnée"><dl class="dj-facts">
      ${djFact('Commande', e(order.order_ref || order.name))}${djFact('Client', e(order.client_name || '—'))}
      ${djFact('Article / modèle', e(order.article || '—'))}${djFact('Quantité', order.quantity ? `${e(order.quantity)} pièces` : '—')}${djFact('État', statusTag(order.status))}
      ${djFact('Complétude', opsCompletion(order.completion))}</dl></section>
    <div class="dash-kpi-row dj-order-metrics" aria-label="Indicateurs de cette commande">${metrics.map(metric => dashKpi(metric, report.kpis, false)).join('')}</div>
    ${dashMissingPanel(report, true)}
    <section class="ops-panel" id="dj-dashboard-documents"><h2>Documents déposés par sous-dossier</h2>${order.folders.filter(folder => folder.can_read).map(folder => `<button class="ops-link-row" data-ops-target="${opsTargetData({launch_id: id, folder: folder.slug, area: 'documents'})}"><strong>${djFolderTitle(folder.slug)}</strong><span>${folder.documents} document(s)</span>${icon('arrow')}</button>`).join('')}</section>
    <div class="dash-grid"><section class="ops-panel" id="ops-concerns"><h2>Alertes et modifications</h2>${alerts.map(opsAction).join('') || opsEmpty('Aucune alerte ouverte.')}</section>
    <section class="ops-panel"><h2>Modifications récentes</h2>${targetActivity ? `<ol class="dash-activity">${targetActivity}</ol>` : opsEmpty('Aucune activité visible.')}</section></div>
  </div>`, 'Tableau de bord / ' + (order.order_ref || order.name));
  dashBind(report);
  app.querySelector('#dj-dashboard-folders').onclick = () => openLaunch(id).catch(showErr);
}

function dashBindRows(root) {
  bindOpsTargets(root);
  // Toute la ligne est cliquable ; le bouton reste la cible clavier.
  root.querySelectorAll('[data-dash-row]').forEach(row => row.addEventListener('click', event => {
    if (event.target.closest('button, a')) return;
    row.querySelector('[data-ops-target]')?.click();
  }));
}

function dashBind(report) {
  dashBindRows(app.querySelector('.dj-dash'));
  app.querySelector('#ops-create')?.addEventListener('click', openNewLaunch);
  const refresh = (filters = false) => {
    const body = app.querySelector('#dash-missing-body');
    body.innerHTML = dashMissingTable(report);
    dashBindRows(body);
    body.querySelector('#dash-more')?.addEventListener('click', () => { state.dashShowAll = true; refresh(); });
    if (filters) { app.querySelector('#dash-filters').innerHTML = dashFilters(report); bindFilters(); }
  };
  const bindFilters = () => app.querySelectorAll('[data-dash-filter]').forEach(button => button.addEventListener('click', () => {
    state.dashFilter = button.dataset.dashFilter; state.dashShowAll = false;
    app.querySelectorAll('[data-dash-filter]').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
    refresh();
  }));
  const selectState = (key, focus = false) => {
    state.dashState = key; state.dashShowAll = false; state.dashFilter = 'all';
    app.querySelectorAll('[data-dash-state]').forEach(b => {
      const active = b.dataset.dashState === key;
      b.setAttribute('aria-selected', String(active)); b.tabIndex = active ? 0 : -1;
      if (active && focus) b.focus();
    });
    refresh(true);
  };
  app.querySelector('#dash-more')?.addEventListener('click', () => { state.dashShowAll = true; refresh(); });
  bindFilters();
  const tabs = [...app.querySelectorAll('[data-dash-state]')];
  tabs.forEach((button, index) => {
    button.tabIndex = button.getAttribute('aria-selected') === 'true' ? 0 : -1;
    button.addEventListener('click', () => selectState(button.dataset.dashState));
    button.addEventListener('keydown', event => {
      const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      if (!step) return;
      event.preventDefault();
      selectState(tabs[(index + step + tabs.length) % tabs.length].dataset.dashState, true);
    });
  });
  const scroll = selector => app.querySelector(selector)?.scrollIntoView({block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
  const panels = {missing_documents: 'missing', pending_documents: 'pending', duplicate_documents: 'duplicate', identification_documents: 'identification'};
  app.querySelectorAll('[data-ops-kpi]').forEach(button => button.onclick = () => {
    const key = button.dataset.opsKpi;
    if (panels[key]) { selectState(panels[key]); scroll('#ops-missing'); }
    else if (key === 'deposited_documents') scroll('#dj-dashboard-documents');
    else if (['alerts', 'inconsistencies', 'unacknowledged_changes'].includes(key)) scroll('#ops-concerns');
    else { state.opsCompletionFilter = key === 'complete_launches' ? 'complete' : key === 'incomplete_launches' ? 'incomplete' : ''; navigate('launches'); }
  });
  dashCountUp();
}

// Chiffres qui montent une seule fois par session (valeur réelle déjà affichée sans animation).
function dashCountUp() {
  if (state.dashCounted || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  state.dashCounted = true;
  const items = [...app.querySelectorAll('.dash-kpi strong, .dash-state-tab strong')].map(el => [el, Number(el.textContent)]).filter(([, n]) => n > 0);
  const start = performance.now();
  const step = now => {
    const t = Math.min((now - start) / 650, 1), eased = 1 - Math.pow(1 - t, 3);
    for (const [el, n] of items) if (el.isConnected) el.textContent = String(Math.round(n * eased));
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

operationsHome = dashboardHome;
home = dashboardHome;
