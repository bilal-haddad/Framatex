'use strict';
// 0.6 — Un QR est un raccourci de navigation, jamais une preuve d'habilitation.
function renderPaper(){
 const d=state.detail;
 const docs=d.folders.filter(f=>f.can_read).flatMap(f=>f.documents);
 return `<section class="paper-section" aria-label="Papier et passeports numériques">
 <div class="section-heading workflow-head"><div><h2>Passerelle papier et passeports numériques</h2>
 <small>Étiquette QR du lancement · empreintes et provenance des versions</small></div></div>
 <div class="panel paper-panel"><div><h3>Retrouver ce dossier depuis le papier</h3>
 <p>Imprimez une étiquette QR pour ce lancement. Après le scan, chaque personne doit se connecter et dispose uniquement de ses propres habilitations.</p>
 <button class="primary tiny" id="paper-qr">Voir l'étiquette QR</button></div><div><h3>Vérifier une version archivée</h3>
 <p>Un passeport montre l'auteur, la version, l'empreinte SHA-256, les décisions et l'état réel d'intégrité du fichier au moment de la vérification.</p>
 ${docs.length?`<div class="intake-docs">${docs.slice(0,20).map(doc=>`<button class="secondary tiny" data-paper-version="${e(doc.latest.id)}">${e(doc.title)} · v${doc.latest.number}</button>`).join('')}</div>`:'<span class="tag">Aucun document accessible</span>'}
 </div></div></section>`;
}
function bindPaper(){
 app.querySelector('#paper-qr')?.addEventListener('click',paperQR);
 app.querySelectorAll('[data-paper-version]').forEach(b=>b.addEventListener('click',()=>paperPassport(b.dataset.paperVersion)));
}
async function paperQR(){
 try{
  const d=state.detail;
  const result=await api(`/api/launches/${encodeURIComponent(d.id)}/paper-link`);
  modal('Étiquette QR du lancement',`<div class="paper-qr-content"><p class="modal-desc">${e(result.notice)}</p>
  <img class="paper-qr-image" src="/api/launches/${encodeURIComponent(d.id)}/paper-qr.png" alt="QR code du dossier">
  <p><strong>${e(result.order_ref||result.launch_name)}</strong></p><p>${e(result.client_name||'Client non renseigné')} · ${e(result.article||result.launch_name)}</p><code>${e(result.launch_id)}</code>
  <p class="workflow-help">Adresse encodée : ${e(result.url)}</p>
  <p class="permission-lock">Sur téléphone, l'adresse doit être accessible sur le réseau autorisé. L'adresse 127.0.0.1 ne fonctionne que sur l'ordinateur qui héberge le serveur.</p>
  <div class="modal-actions"><button class="secondary" id="paper-close">Fermer</button><a class="secondary" href="/api/launches/${encodeURIComponent(d.id)}/paper-qr.png" download="qr-${e(result.order_ref||d.id)}.png">Télécharger le QR</a><button class="primary" id="paper-print">Ouvrir l'étiquette à imprimer</button></div></div>`,true);
  overlay.querySelector('#paper-close').onclick=closeModal;
  overlay.querySelector('#paper-print').onclick=()=>window.open(`/api/launches/${encodeURIComponent(d.id)}/paper-label`,'_blank','noopener');
 }catch(err){showErr(err)}
}
async function paperPassport(id){
 try{
  const p=await api(`/api/document-versions/${encodeURIComponent(id)}/passport`);
  const verified=p.integrity.status==='intact';
  const stateLabel={intact:'Empreinte et taille conformes',mismatch:'Incohérence détectée',missing:'Fichier absent du stockage',unavailable:'Lecture du stockage impossible'}[p.integrity.status]||'État inconnu';
  const rows=(p.reviews||[]).map(r=>`<div class="version-row"><div><strong>${e(r.decision)}</strong><div class="version-meta">${e(r.reviewer_name)} · ${niceDate(r.reviewed_at)}</div><p>${e(r.comment||'Sans commentaire')}</p></div></div>`).join('');
  modal(`Passeport · ${p.title}`,`<div class="paper-passport"><p class="modal-desc">Version ${p.version} ${p.is_current?'(courante)':'(archivée)'} · ${e(p.folder)} · ${e(p.document_type)}</p>
  <p><span class="tag ${verified?'green':'orange'}">${e(stateLabel)}</span></p>
  <div class="info-pair"><label>Fichier original</label><span>${e(p.original_filename)}</span></div>
  <div class="info-pair"><label>Auteur du dépôt</label><span>${e(p.uploader.name)} · ${niceDate(p.uploaded_at)}</span></div>
  <div class="info-pair"><label>Taille enregistrée</label><span>${sizeText(p.size)}</span></div>
  <div class="info-pair"><label>Empreinte SHA-256 enregistrée</label><code class="paper-digest">${e(p.sha256_registered)}</code></div>
  ${p.integrity.actual_sha256?`<div class="info-pair"><label>Empreinte recalculée</label><code class="paper-digest">${e(p.integrity.actual_sha256)}</code></div>`:''}
  ${p.previous_version?`<div class="info-pair"><label>Version précédente</label><span>v${p.previous_version.number} · ${e(p.previous_version.sha256_registered.slice(0,16))}…</span></div>`:''}
  <h3>Décisions liées à cette version</h3>${rows||'<p class="workflow-help">Aucune décision de validation enregistrée.</p>'}
  <p class="permission-lock">${e(p.notice)}</p><div class="modal-actions"><button class="secondary" id="paper-back">Fermer</button><button class="primary" id="paper-refresh">Recalculer l’empreinte</button></div></div>`,true);
  overlay.querySelector('#paper-back').onclick=closeModal;
  overlay.querySelector('#paper-refresh').onclick=()=>paperPassport(id);
 }catch(err){showErr(err)}
}
// La route du QR ne contient qu'un UUID ; ne jamais utiliser cet UUID comme permission.
function paperTargetFromHash(hash){
 const match=/^#\/(?:launch|passport)\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/i.exec(hash||'');
 return match ? match[1] : null;
}
function passportValue(value){return value===null||value===undefined||value===''?'Non renseigné':e(String(value))}
async function paperOrderPassport(id){
 const p=await api(`/api/launches/${encodeURIComponent(id)}/order-passport`),v=p.sheet.values,labels=p.sheet.labels;
 const fields=Object.entries(labels).filter(([key])=>key!=='client_account_id').map(([key,label])=>`<div class="passport-field"><small>${e(label)}</small><strong>${passportValue(v[key])}</strong></div>`).join('');
 const client=v.client_account?`${e(v.client_account.client_code)} · ${e(v.client_account.raison_sociale)}`:'Non renseigné';
 const folders=p.folders.map(f=>`<details class="passport-folder" ${f.can_read?'open':''}><summary><span class="folder-dot ${e(f.slug)}"></span>${e(f.label)}${f.can_read?`<small>${f.documents||0} document(s)</small>`:'<small>Accès non autorisé</small>'}</summary>${f.can_read?`<p>${e(f.completion?.label||'Complétude non configurée')} · ${f.pending_validation||0} validation(s) en attente · ${f.alerts||0} alerte(s)</p>`:''}</details>`).join('');
 const list=(rows,empty)=>rows.length?`<ul>${rows.map(x=>`<li>${e(x.folder||'Commande')} · ${e(x.title||x.name||'Alerte')}</li>`).join('')}</ul>`:`<p class="passport-muted">${e(empty)}</p>`;
 mount(`<main class="mobile-passport"><header><img src="/assets/brand/logo-framatex-plaque-240.webp" alt="FRAMATEX"><span>PASSEPORT NUMÉRIQUE</span></header><section class="passport-hero"><p>Dossier Jaune</p><h1>${passportValue(v.order_ref||v.name)}</h1><span>${passportValue(v.client_name)}</span><button class="secondary" id="passport-refresh">Actualiser</button></section><section class="passport-card"><h2>Fiche commande</h2><div class="passport-grid"><div class="passport-field"><small>N° client</small><strong>${client}</strong></div>${fields}</div></section><section class="passport-card"><h2>Partenaires associés</h2>${p.partners.length?`<ul>${p.partners.map(x=>`<li><strong>${e(x.type)}</strong> · ${e(x.name)}${x.reference?` · ${e(x.reference)}`:''}</li>`).join('')}</ul>`:'<p class="passport-muted">Aucun partenaire renseigné.</p>'}</section><section class="passport-card"><h2>Documents</h2><p class="passport-completion">${e(p.completion?.label||'Complétude non configurée')}</p>${folders}</section><section class="passport-card"><h2>Actions à traiter</h2><h3>Pièces manquantes</h3>${list(p.missing_documents,'Aucune pièce manquante accessible.')}<h3>En attente de validation</h3>${list(p.pending_validation,'Aucune validation en attente accessible.')}<h3>Alertes</h3>${list(p.alerts,'Aucune alerte accessible.')}</section><section class="passport-card"><h2>Lancements associés</h2>${list(p.related_launches,'Aucun autre lancement accessible pour cette commande.')}</section><footer>Dernière mise à jour : ${niceDate(p.last_modified)}<br>${e(p.notice)}<br><button class="primary" id="passport-open">Ouvrir le dossier complet</button></footer></main>`,'Passeport numérique');
 app.querySelector('#passport-refresh').onclick=()=>paperOrderPassport(id);
 app.querySelector('#passport-open').onclick=()=>{window.location.hash=p.full_folder_url;openLaunch(id,'jaune')};
}
async function paperOpenDeepLink(){
 const id=paperTargetFromHash(window.location.hash);
 if(!id)return false;
 try{if(/^#\/passport\//i.test(window.location.hash))await paperOrderPassport(id);else await openLaunch(id,'jaune');return true}catch(err){showErr(err);return false}
}
