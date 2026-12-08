'use strict';
// 0.6 — Un QR est un raccourci de navigation, jamais une preuve d'habilitation.
function renderPaper(){
 const d=state.detail;
 const docs=d.folders.filter(f=>f.can_read).flatMap(f=>f.documents);
 return `<section class="paper-section" aria-label="QR du dossier et intégrité des versions">
 <div class="section-heading workflow-head"><div><h2>QR du dossier et intégrité des versions</h2>
 <small>Étiquette QR du dossier · empreintes et provenance des versions</small></div></div>
 <div class="panel paper-panel"><div><h3>Retrouver ce dossier depuis le papier</h3>
 <p>Imprimez une étiquette QR pour ce lancement. Après le scan, chaque personne doit se connecter et dispose uniquement de ses propres habilitations.</p>
 <button class="primary tiny" id="paper-offline-qr">Créer un QR autonome hors connexion</button>
 <button class="secondary tiny" id="paper-qr">QR dynamique sécurisé</button></div><div><h3>Vérifier une version archivée</h3>
 <p>La fiche « Intégrité de la version » montre l'auteur, la version, l'empreinte SHA-256, les décisions et l'état réel du fichier au moment de la vérification.</p>
 ${docs.length?`<div class="intake-docs">${docs.slice(0,20).map(doc=>`<button class="secondary tiny" data-paper-version="${e(doc.latest.id)}">${e(doc.title)} · v${doc.latest.number}</button>`).join('')}</div>`:'<span class="tag">Aucun document accessible</span>'}
 </div></div></section>`;
}
function bindPaper(){
 app.querySelector('#paper-qr')?.addEventListener('click',paperQR);
 app.querySelector('#paper-offline-qr')?.addEventListener('click',paperAutonomous);
 app.querySelectorAll('[data-paper-version]').forEach(b=>b.addEventListener('click',()=>paperPassport(b.dataset.paperVersion)));
}
async function paperAutonomous(){
 try{
  const d=state.detail, data=await api(`/api/launches/${encodeURIComponent(d.id)}/autonomous-passport/options`);
  const fields=data.fields;
  const savedFields=data.saved_fields||[];
  const rows=fields.map(f=>`<label class="field"><span><input type="checkbox" data-autonomous-field="${e(f.key)}" ${(savedFields.length?savedFields.includes(f.key):f.default)&&f.available?'checked':''} ${f.available&&data.can_generate?'':'disabled'}> ${e(f.label)}</span>${f.available?`<small>${e(String(f.value))}</small>`:'<small>Non renseigné</small>'}</label>`).join('');
  modal('QR autonome — aperçu et sélection',`<p class="modal-desc">QR du Dossier Jaune global : texte lisible hors connexion. Données personnelles, prix et documents exclus. Version actuelle : ${e(niceDate(data.revision))}. La sélection est enregistrée avec ce dossier.</p>${data.can_generate?'':'<p class="permission-lock" role="status">Sélection en lecture seule. La création ou l’actualisation du QR nécessite le droit de modification du dossier.</p>'}<div class="paper-autonomous-fields">${rows}</div><p id="autonomous-result" aria-live="polite"></p><div class="paper-autonomous-output" id="autonomous-output"></div><div class="modal-actions"><button class="secondary" id="autonomous-close">Fermer</button>${data.can_generate?`<button class="secondary" id="autonomous-pdf">Télécharger la fiche PDF</button><button class="primary" id="autonomous-generate">${savedFields.length?'Enregistrer / actualiser le QR':'Générer et enregistrer le QR'}</button>`:''}</div>`,true);
  overlay.querySelector('#autonomous-close').onclick=closeModal;
  const chosen=()=>[...overlay.querySelectorAll('[data-autonomous-field]:checked')].map(x=>x.dataset.autonomousField);
  overlay.querySelector('#autonomous-generate')?.addEventListener('click',async()=>{try{await api(`/api/launches/${encodeURIComponent(d.id)}/autonomous-passport/qr.png`,{method:'POST',body:JSON.stringify({fields:chosen()})});await paperSavedQR()}catch(err){showErr(err)}});
  overlay.querySelector('#autonomous-pdf')?.addEventListener('click',async()=>{try{const res=await api(`/api/launches/${encodeURIComponent(d.id)}/autonomous-passport.pdf`,{method:'POST',body:JSON.stringify({fields:chosen()})});const url=URL.createObjectURL(await res.blob());const a=document.createElement('a');a.href=url;a.download='passeport-commande.pdf';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(err){showErr(err)}});
 }catch(err){showErr(err)}
}
async function paperSavedQR(){
 try{
  const d=state.detail,id=encodeURIComponent(d.id),saved=await api(`/api/launches/${id}/autonomous-passport/saved`);
  if(!saved.saved){if(saved.can_generate){await paperAutonomous();return}modal('QR autonome indisponible',`<div class="paper-qr-content"><p class="permission-lock" role="status">Aucun QR autonome n’a encore été enregistré pour ce Dossier Jaune. Demandez à un administrateur de le générer ; vous pourrez ensuite le consulter, le télécharger et l’imprimer ici.</p><div class="modal-actions"><button class="secondary" id="paper-close">Fermer</button><button class="secondary" id="paper-dynamic-secondary">QR dynamique sécurisé</button></div></div>`,true);overlay.querySelector('#paper-close').onclick=closeModal;overlay.querySelector('#paper-dynamic-secondary').onclick=paperQR;return}
  const warning=saved.stale?'<p class="permission-lock" role="status"><strong>QR à actualiser.</strong> Les données de la commande ont changé depuis sa génération. Le QR actuel reste disponible jusqu’à son actualisation.</p>':'';
  modal('QR autonome du dossier',`<div class="paper-qr-content"><p class="modal-desc">QR du Dossier Jaune global, enregistré le ${e(niceDate(saved.generated_at))}. Il contient du texte lisible hors connexion et conserve la sélection de champs.</p>${warning}<img class="paper-qr-image" src="${e(saved.png_url)}?v=${e(saved.fingerprint)}" alt="QR autonome enregistré, lisible hors connexion"><details><summary>Informations encodées</summary><pre class="paper-passport-text">${e(saved.payload)}</pre></details><div class="modal-actions"><button class="secondary" id="paper-close">Fermer</button><a class="secondary" href="${e(saved.png_url)}" download="passeport-commande.png">Télécharger le QR PNG</a><a class="secondary" href="${e(saved.pdf_url)}">Télécharger la fiche PDF</a><button class="secondary" id="paper-offline-print">Imprimer le QR</button><button class="secondary" id="paper-dynamic-secondary">QR dynamique sécurisé</button>${saved.can_generate?`<button class="primary" id="paper-offline-refresh">${saved.stale?'Actualiser le QR':'Modifier la sélection / actualiser'}</button>`:''}</div></div>`,true);
  overlay.querySelector('#paper-close').onclick=closeModal;
  overlay.querySelector('#paper-offline-refresh')?.addEventListener('click',paperAutonomous);
  overlay.querySelector('#paper-dynamic-secondary').onclick=paperQR;
  overlay.querySelector('#paper-offline-print').onclick=async()=>{const printWindow=window.open('','_blank');if(!printWindow){showErr(new Error('Autorisez temporairement la fenêtre d’impression.'));return}try{printWindow.opener=null;const blob=await (await api(`/api/launches/${id}/autonomous-passport/saved.png`)).blob(),reader=new FileReader();reader.onload=()=>{printWindow.document.write(`<!doctype html><meta charset="utf-8"><title>Passeport commande</title><style>body{margin:0;display:grid;place-items:center;min-height:100vh}img{width:min(80vw,520px)}</style><img alt="QR autonome FRAMATEX" src="${reader.result}">`);printWindow.document.close();printWindow.onload=()=>{printWindow.print();printWindow.onafterprint=()=>printWindow.close()}};reader.readAsDataURL(blob)}catch(err){printWindow.close();showErr(err)}};
 }catch(err){showErr(err)}
}
async function paperQR(){
 try{
  const d=state.detail;
  const result=await api(`/api/launches/${encodeURIComponent(d.id)}/paper-link`);
  const id=encodeURIComponent(d.id),ref=result.order_ref||result.launch_name;
  const details=[result.client_name,result.article].filter(Boolean).map(e).join(' · ');
  const ready=result.mobile_ready!==false;
  modal('QR code de la commande',`<div class="paper-qr-content">
  ${ready?`<img class="paper-qr-image" src="/api/launches/${id}/paper-qr.png" alt="QR code de la commande ${e(ref)}">`:''}
  <p><strong>${e(ref)}</strong></p>${details?`<p>${details}</p>`:''}
  ${ready?`<p class="workflow-help">Scannez ce code avec le téléphone pour ouvrir le passeport numérique de la commande. Connexion requise ; seules les informations autorisées sont affichées.</p>`
  :`<p class="permission-lock paper-origin-warning" role="status"><strong>QR code indisponible sur téléphone.</strong> L’accès mobile n’est pas activé sur ce poste. Contactez l’administrateur de FRAMATEX.</p>`}
  <div class="modal-actions"><button class="secondary" id="paper-close">Fermer</button>${ready?`<a class="secondary" href="/api/launches/${id}/paper-qr.png" download="qr-${e(ref)}.png">Télécharger le QR</a><button class="primary" id="paper-print">Imprimer l’étiquette</button>`:''}</div></div>`,true);
  overlay.querySelector('#paper-close').onclick=closeModal;
  overlay.querySelector('#paper-print')?.addEventListener('click',()=>window.open(`/api/launches/${id}/paper-label`,'_blank','noopener'));
 }catch(err){showErr(err)}
}
async function paperPassport(id){
 try{
  const p=await api(`/api/document-versions/${encodeURIComponent(id)}/passport`);
  const verified=p.integrity.status==='intact';
  const stateLabel={intact:'Empreinte et taille conformes',mismatch:'Incohérence détectée',missing:'Fichier absent du stockage',unavailable:'Lecture du stockage impossible'}[p.integrity.status]||'État inconnu';
  const rows=(p.reviews||[]).map(r=>`<div class="version-row"><div><strong>${e(r.decision)}</strong><div class="version-meta">${e(r.reviewer_name)} · ${niceDate(r.reviewed_at)}</div><p>${e(r.comment||'Sans commentaire')}</p></div></div>`).join('');
  modal(`Intégrité de la version · ${p.title}`,`<div class="paper-passport"><p class="modal-desc">Version ${p.version} ${p.is_current?'(courante)':'(archivée)'} · ${e(p.folder)} · ${e(p.document_type)}</p>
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
// Fiche affichée quand le dossier du QR ne peut pas être montré : jamais l'écran précédent.
function paperPassportProblem(id,err){
 const status=err&&err.status;
 const [title,text]=status===404?['Dossier introuvable','Ce QR ne correspond à aucun dossier actif. Il a peut-être été supprimé ou l’étiquette est périmée.']
  :status===403?['Accès non autorisé','Vous êtes connecté, mais vos habilitations ne permettent pas de consulter ce dossier. Demandez l’accès à votre responsable.']
  :status===401?['Connexion requise','Votre session a expiré. Reconnectez-vous puis scannez de nouveau le QR.']
  :['Dossier momentanément indisponible','Le serveur FRAMATEX ne répond pas. Vérifiez la connexion au réseau puis réessayez.'];
 paperPassportState.id=null;
 mount(`<main class="mobile-passport" data-passport-state="${status||'error'}"><header><img src="/assets/brand/logo-framatex-plaque-240.webp" alt="FRAMATEX"><span>PASSEPORT NUMÉRIQUE</span></header>
 <section class="passport-problem" role="alert"><h1>${e(title)}</h1><p>${e(text)}</p>
 <div class="passport-problem-actions">${!status||status>=500?`<button class="secondary" id="passport-retry">Réessayer</button>`:''}<button class="primary" id="passport-home">Retour au tableau de bord</button></div></section></main>`);
 app.querySelector('#passport-retry')?.addEventListener('click',()=>paperOrderPassport(id));
 app.querySelector('#passport-home').onclick=()=>navigate('home');
}
const paperPassportState={id:null,loadedAt:0};
async function paperOrderPassport(id){
 let p;
 try{p=await api(`/api/launches/${encodeURIComponent(id)}/order-passport`)}catch(err){paperPassportProblem(id,err);return}
 const v=p.sheet.values,labels=p.sheet.labels;
 paperPassportState.id=id;paperPassportState.loadedAt=Date.now();
 const fields=Object.entries(labels).filter(([key])=>key!=='client_account_id').map(([key,label])=>`<div class="passport-field"><small>${e(label)}</small><strong>${passportValue(v[key])}</strong></div>`).join('');
 const client=v.client_account?`${e(v.client_account.client_code)} · ${e(v.client_account.raison_sociale)}`:'Non renseigné';
 const folders=p.folders.map(f=>`<details class="passport-folder" ${f.can_read?'open':''}><summary><span class="folder-dot ${e(f.slug)}"></span>${e(f.label)}${f.can_read?`<small>${f.documents||0} document(s)</small>`:'<small>Accès non autorisé</small>'}</summary>${f.can_read?`<p>${e(f.completion?.label||'Complétude non configurée')} · ${f.pending_validation||0} validation(s) en attente · ${f.alerts||0} alerte(s)</p>`:''}</details>`).join('');
 const list=(rows,empty)=>rows.length?`<ul>${rows.map(x=>`<li>${e(x.folder||'Commande')} · ${e(x.title||x.name||'Alerte')}</li>`).join('')}</ul>`:`<p class="passport-muted">${e(empty)}</p>`;
 mount(`<main class="mobile-passport" data-passport-id="${e(id)}"><header><button type="button" class="passport-back" id="passport-back" aria-label="Revenir à l’écran précédent">←</button><img src="/assets/brand/logo-framatex-plaque-240.webp" alt="FRAMATEX"><span>PASSEPORT NUMÉRIQUE</span></header><section class="passport-hero"><p>Dossier Jaune</p><h1>${passportValue(v.order_ref||v.name)}</h1><span>${passportValue(v.client_name)}</span><button class="secondary" id="passport-refresh">Actualiser</button><small class="passport-updated" id="passport-updated" aria-live="polite"></small></section><section class="passport-card"><h2>Fiche commande</h2><div class="passport-grid"><div class="passport-field"><small>N° client</small><strong>${client}</strong></div>${fields}</div></section><section class="passport-card"><h2>Partenaires associés</h2>${p.partners.length?`<ul>${p.partners.map(x=>`<li><strong>${e(x.type)}</strong> · ${e(x.name)}${x.reference?` · ${e(x.reference)}`:''}</li>`).join('')}</ul>`:'<p class="passport-muted">Aucun partenaire renseigné.</p>'}</section><section class="passport-card"><h2>Documents</h2><p class="passport-completion">${e(p.completion?.label||'Complétude non configurée')}</p>${folders}</section><section class="passport-card"><h2>Actions à traiter</h2><h3>Pièces manquantes</h3>${list(p.missing_documents,'Aucune pièce manquante accessible.')}<h3>En attente de validation</h3>${list(p.pending_validation,'Aucune validation en attente accessible.')}<h3>Alertes</h3>${list(p.alerts,'Aucune alerte accessible.')}</section><section class="passport-card"><h2>Lancements associés</h2>${list(p.related_launches,'Aucun autre lancement accessible pour cette commande.')}</section><footer>Dernière mise à jour : ${niceDate(p.last_modified)}<br>${e(p.notice)}<br><button class="primary" id="passport-open">Ouvrir le dossier complet</button></footer></main>`,'Passeport numérique');
 app.querySelector('#passport-refresh').onclick=()=>paperOrderPassport(id);
 app.querySelector('#passport-back').onclick=()=>(window.fxGoBack?window.fxGoBack():navigate('launches'));
 app.querySelector('#passport-open').onclick=()=>openLaunch(id,'jaune');
 const stamp=app.querySelector('#passport-updated');
 if(stamp)stamp.textContent='Actualisé à '+new Date(paperPassportState.loadedAt).toLocaleTimeString('fr-FR',{hour:'2-digit',minute:'2-digit'});
}
async function paperOpenDeepLink(){
 const view=/^#\/vue\/([a-z-]{2,30})$/.exec(window.location.hash||'');
 if(view){await navigate(view[1]);return true}
 const id=paperTargetFromHash(window.location.hash);
 if(!id)return false;
 try{if(/^#\/passport\//i.test(window.location.hash))await paperOrderPassport(id);else await openLaunch(id,'jaune');return true}catch(err){showErr(err);return false}
}

// Un passeport affiché depuis plus de 30 s est rechargé au retour sur l'onglet ou après une restauration
// de page par le navigateur : l'écran ne montre jamais un état ancien comme s'il était actuel.
function paperRefreshIfStale(){
 if(document.visibilityState!=='visible'||!paperPassportState.id||!app.querySelector('.mobile-passport[data-passport-id]'))return;
 if(Date.now()-paperPassportState.loadedAt>30000)paperOrderPassport(paperPassportState.id);
}
if(typeof document!=='undefined'&&typeof window!=='undefined'){
 document.addEventListener('visibilitychange',paperRefreshIfStale);
 window.addEventListener('pageshow',evt=>{if(evt.persisted)paperRefreshIfStale()});
}
