/* Guide de prise en main et chatbot métier. */
'use strict';
const FRAMAT_GUIDE_QUICK = [
 ['Où déposer une facture ?', 'Déposer une facture','folder'],
 ['Voir mes priorités', 'Mes priorités','activity'],
 ['Comment vérifier une exigence client ?', 'Exigences client','file'],
 ['Comment retrouver une pièce ?', 'Retrouver un document','search'],
 ['Expliquer le statut d’un dossier', 'Comprendre un statut','info'],
 ['Comment consulter la mémoire métier ?', 'Consulter la mémoire métier','info'],
];
let faqCatalogState = {categories: [], questions: []};
const FRAMAT_BUSINESS_QUICK = [
 ['Liste les commandes consultables', 'Lister les commandes','folder'],
 ['Quelles pièces manquent pour cette commande ?', 'Pièces manquantes','file'],
 ['Quels retours d’expérience avons-nous sur cette commande ?', 'Mémoire métier','search'],
 ['Quelles sont les anomalies et les priorités ?', 'Analyser les priorités','activity'],
];
const assistantThreads = {assistant: [], chatbot: []};
let assistantContextLaunch = null;
let guideContextLaunch = null;
let assistantConversation = null;
let assistantGeneration = 0;
function resetAssistant(){
 assistantThreads.assistant=[];assistantThreads.chatbot=[];
 assistantContextLaunch=null;guideContextLaunch=null;assistantConversation=null;assistantGeneration++;
}
function openGuide(){return assistantPage()}
function assistantQuickButtons(business){
 return (business?FRAMAT_BUSINESS_QUICK:FRAMAT_GUIDE_QUICK).map(([question,label,ico])=>`<button type="button" class="assistant-quick-chip" data-assistant-question="${e(question)}">${icon(ico)} ${e(label)}</button>`).join('');
}
function guideNavigation(response){
 return response?.destination?`<button class="assistant-followup" type="button" data-guide-destination>${icon('folder')} ${response.destination==='assistant'?'Ouvrir la FAQ intelligente':'Ouvrir la rubrique'} ${icon('arrow')}</button>`:'';
}
function assistantFaqCatalog(catalog){
 const groups=(catalog?.categories||[]).map(category=>{
  const questions=(catalog.questions||[]).filter(item=>item.category===category.id);
  return `<details class="assistant-faq-category"><summary>${icon('folder')}<span>${e(category.label)}</span><small>${category.count} question(s)</small></summary><div class="assistant-faq-questions">${questions.map(item=>`<button type="button" class="assistant-faq-question" data-assistant-question="${e(item.question)}">${icon('arrow')}<span>${e(item.question)}</span></button>`).join('')}</div></details>`;
 }).join('');
 return groups||'<p class="assistant-answer-note">Aucune question de procédure n’est accessible avec vos habilitations.</p>';
}
const ASSISTANT_BADGES=Object.freeze({
 missing:'Manquant',pending_validation:'À valider',to_verify:'À vérifier',incompatible:'Incompatible',
 urgent:'Échéance dépassée',high:'À traiter',normal:'À suivre',
});
function assistantSourceButton(source,shortLabel){
 if(!source)return '';
 const label=e(source.entry.label);
 return `<button class="assistant-followup" type="button" data-assistant-source="${source.index}" title="${label}">${icon('folder')} <span>${shortLabel?`${e(shortLabel)}<span class="sr-only"> · ${label}</span>`:label}</span></button>`;
}
function assistantComparison(section,sources){
 const rows=section.items.map(item=>{
  const order=item.order;
  const fields=Object.entries(order.fields).map(([label,value])=>`<div><dt>${e(label)}</dt><dd>${e(value)}</dd></div>`).join('');
  return `<tr><th scope="row"><strong>${e(order.reference)}</strong>${order.name!==order.reference?`<span class="assistant-comparison-name">${e(order.name)}</span>`:''}${assistantSourceButton(sources.get(item.source_id),'Ouvrir le dossier')}</th><td><span class="assistant-status">${e(order.status||'Non renseigné')}</span></td><td>${fields?`<dl>${fields}</dl>`:'<span class="assistant-muted">Non renseigné</span>'}</td></tr>`;
 }).join('');
 return `<div class="assistant-table-scroll" role="region" aria-label="${e(section.title)}" tabindex="0"><table class="assistant-comparison"><caption class="sr-only">${e(section.title)}</caption><thead><tr><th scope="col">Commande</th><th scope="col">Statut</th><th scope="col">Données de production</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function assistantAnswerItems(section,sources){
 const tag=section.ordered?'ol':'ul';
 const items=section.items.map(item=>{
  const link=assistantSourceButton(sources.get(item.source_id), sources.get(item.source_id)?.entry.note_id ? "Ouvrir la note" : null);
  const badge=Object.hasOwn(ASSISTANT_BADGES,item.status)?ASSISTANT_BADGES[item.status]:null;
  if(!badge)return `<li><p>${e(item.text)}</p>${link}</li>`;
  return `<li><div class="assistant-finding"><div class="assistant-finding-head"><strong>${e(item.heading)}</strong><span class="assistant-status" data-status="${e(item.status)}">${e(badge)}</span></div><p>${e(item.detail||item.text)}</p>${link}</div></li>`;
 }).join('');
 return items?`<${tag} class="${section.ordered?'assistant-answer-steps':'assistant-answer-items'}">${items}</${tag}>`:'';
}
function assistantResponseContent(response){
 const sources=new Map((response.citations||[]).map((entry,index)=>[entry.id,{entry,index}]));
 const sections=(response.sections||[]).map(section=>{
  const content=section.comparison&&section.items.length&&section.items.every(item=>item.order)
   ?assistantComparison(section,sources):assistantAnswerItems(section,sources);
  return `<section class="assistant-answer-section"><h3>${e(section.title)}</h3>${section.note?`<p class="assistant-answer-note">${e(section.note)}</p>`:''}${content}</section>`;
 }).join('');
 return `<h2 class="assistant-answer-title">${e(response.title||'Framatex Assist')}</h2>${sections||`<p class="assistant-answer-paragraph">${e(response.answer)}</p>`}${guideNavigation(response)}${response.source?`<small class="assistant-answer-origin">${e(response.source)}</small>`:''}`;
}
function guideMessage(kind, value, response=null){
 const isBot=kind==='bot';
 return `<div class="assistant-msg assistant-msg-${isBot?'bot':'user'}">${isBot?`<span class="assistant-msg-avatar">${icon('layers')}</span>`:''}<div class="assistant-bubble">${isBot?assistantResponseContent(response||{answer:value}):`<p>${e(value)}</p>`}</div></div>`;
}
function bindGuideNavigation(bubble,response){
 bubble.querySelectorAll('[data-guide-destination], [data-assistant-source]').forEach(button=>{
  button.addEventListener('click',async()=>{try{
   const source=response.citations?.[button.dataset.assistantSource];
   const target=source||response;
   if(source?.partner_id){
    await bmPartnerSheet(source.partner_id);
   }else if(source?.note_id){
    const note=await api('/api/workspace/business-memory/'+encodeURIComponent(source.note_id));
    modal('Note de mémoire métier',bmNoteCard(note),true);
    bmBindNotes(overlay,()=>Promise.resolve());
   }else if(target.launch_id&&(source||target.destination==='detail')){
    await openLaunch(target.launch_id,target.folder||state.folder);
    if(source?.version_id)await operationsDocument(source.document_id,source.version_id,source.location);
    else if(source?.document_id)openVersions(source.document_id);
    else focusWorkspaceArea(target.area);
   }else if(target.destination)await navigate(target.destination);
  }catch(err){showErr(err)}});
 });
}
function paintAssistantThread(revealResponse=false){
 const area=app.querySelector('#assistant-thread');if(!area)return;
 const business=state.view==='chatbot';
 const assistantThread=assistantThreads[business?'chatbot':'assistant'];
 const greeting=business?'Posez une question sur une commande, ses pièces ou les retours d’expérience.':'Posez une question sur l’utilisation de FRAMATEX ou choisissez une procédure vérifiée.';
 area.innerHTML=`<div class="assistant-msg assistant-msg-bot"><span class="assistant-msg-avatar">${icon('layers')}</span><div class="assistant-bubble"><strong>Bonjour !</strong><p>${greeting}</p></div></div>`+assistantThread.map(item=>guideMessage(item.kind,item.text,item.response)).join('');
 area.querySelectorAll('.assistant-msg').forEach((message,index)=>{
  const response=assistantThread[index-1]?.response;
  if(response)bindGuideNavigation(message,response);
 });
 if(revealResponse)revealAssistantMessage(area,area.lastElementChild);
 else area.scrollTop=area.scrollHeight;
}
function revealAssistantMessage(area,message){
 if(message)area.scrollTop+=message.getBoundingClientRect().top-area.getBoundingClientRect().top-12;
}
async function askGuide(question, area='assistant'){
 const q=String(question||'').trim();if(q.length<2||q.length>1000)return;
 const isMain=area==='assistant';
 const view=state.view;
 const business=isMain&&view==='chatbot';
 const assistantThread=assistantThreads[business?'chatbot':'assistant'];
 const generation=assistantGeneration;
 const input=app.querySelector(isMain?'#assistant-question':'#rail-question');
 const form=app.querySelector(isMain?'#assistant-form':'#rail-form');
 if(form?.dataset.busy==='1')return;
 if(form)form.dataset.busy='1';if(input)input.disabled=true;
 const submit=form?.querySelector('button[type="submit"]');if(submit)submit.disabled=true;
 let miniResult=null;
 if(isMain){assistantThread.push({kind:'user',text:q});paintAssistantThread()}
 else {
  const panel=app.querySelector('#inline-chat');if(panel){
   panel.insertAdjacentHTML('beforeend',guideMessage('user',q));
   panel.insertAdjacentHTML('beforeend',`<div class="assistant-msg assistant-msg-bot pending"><span class="assistant-msg-avatar">${icon('layers')}</span><div class="assistant-bubble"><p>Je vérifie la procédure…</p></div></div>`);
   miniResult=panel.querySelector('.pending:last-child');panel.scrollTop=panel.scrollHeight;
  }
 }
 try{
  const endpoint=business?'/api/assistant/chat?business_only=true':'/api/assistant/faq';
  const payload=business?{question:q,launch_id:assistantContextLaunch,conversation:assistantConversation}
    :{question:q,launch_id:isMain?guideContextLaunch:null};
  const response=await api(endpoint,{method:'POST',body:JSON.stringify(payload)});
  if(generation!==assistantGeneration||!state.me||(isMain&&assistantThreads[view]!==assistantThread))return;
  if(business&&Object.hasOwn(response,'conversation')){
   assistantContextLaunch=null;assistantConversation=response.conversation;
  }
  if(isMain){
   assistantThread.push({kind:'bot',text:response.answer,response});
   if(state.view===view)paintAssistantThread(true);
  }
  else if(miniResult){
   const b=miniResult.querySelector('.assistant-bubble');
   b.innerHTML=assistantResponseContent(response);
   bindGuideNavigation(b,response);
   miniResult.classList.remove('pending');revealAssistantMessage(miniResult.parentElement,miniResult);
  }
 }catch(err){
  if(generation!==assistantGeneration||!state.me||err.cancelled||(isMain&&assistantThreads[view]!==assistantThread))return;
  if(isMain){assistantThread.push({kind:'bot',text:'Impossible de traiter cette question pour le moment. '+(err.message||'')});if(state.view===view)paintAssistantThread()}
  else if(miniResult)miniResult.querySelector('.assistant-bubble').textContent=err.message||'Réponse indisponible.';
 }finally{
  if(form)form.dataset.busy='0';if(input)input.disabled=false;if(submit)submit.disabled=false;
  if(input?.isConnected){input.value='';input.focus({preventScroll:true})}
 }
}
function bindInlineAssistant(){
 const form=app.querySelector('#rail-form');
 form?.addEventListener('submit',ev=>{ev.preventDefault();askGuide(form.querySelector('input')?.value,'rail')});
 app.querySelectorAll('[data-rail-question]').forEach(b=>b.addEventListener('click',()=>askGuide(b.dataset.railQuestion,'rail')));
}
async function assistantPage(){return renderAssistantPage(false)}
async function chatbotPage(){return renderAssistantPage(true)}
async function renderAssistantPage(business){
 const view=business?'chatbot':'assistant';
 if(state.view==='detail'&&state.detail?.id){
  if(business){assistantContextLaunch=state.detail.id;assistantConversation=null}
  else guideContextLaunch=state.detail.id;
 }
 state.view=view;
 if(business&&!state.launches?.length)try{state.launches=await api('/api/launches')}catch{state.launches=[]}
 if(state.view!==view)return;
 const recent=(state.launches||[]).slice(0,3);
 if(!business){try{faqCatalogState=await api('/api/assistant/faq/catalog')}catch{faqCatalogState={categories:[],questions:[]}}}
 const title=business?'Chatbot métier':'FAQ intelligente';
 const intro=business?'Questions sur les commandes, les documents et la mémoire métier, avec les sources consultées.':'Procédures vérifiées de FRAMATEX, recherche par catégorie et question libre, adaptées à vos habilitations.';
 const details=business?`<div class="assistant-context-links">${recent.map(l=>`<button data-assistant-launch="${e(l.id)}">${icon('folder')}<span><strong>${e(l.order_ref||l.name)}</strong><small>${e(l.name)}</small></span>${icon('arrow')}</button>`).join('')}</div>
   <p id="assistant-scope" role="status"></p>`:`<div class="assistant-context-links">
   <button data-view="launches">${icon('folder')}<span><strong>Dossiers jaunes</strong></span>${icon('arrow')}</button>
   <button data-view="actions">${icon('activity')}<span><strong>Mes actions</strong></span>${icon('arrow')}</button>
   </div><section class="assistant-faq-catalog"><h3>Questions par catégorie</h3>${assistantFaqCatalog(faqCatalogState)}</section>`;
 mount(`<div class="assistant-page"><div class="assistant-main"><div class="assistant-page-heading"><div><h1>${title}</h1><p>${intro}</p></div><button type="button" id="assistant-reset" class="secondary">${icon('plus')} Nouvelle conversation</button></div>
 <div class="assistant-thread" id="assistant-thread" role="log" aria-live="polite" aria-label="Conversation"></div>
 <div class="assistant-composer-sticky"><div class="assistant-quick">${assistantQuickButtons(business)}</div>
 <form id="assistant-form" class="assistant-chat-form"><label for="assistant-question" class="sr-only">Votre question</label>${icon('file')}<textarea id="assistant-question" rows="2" autocomplete="off" maxlength="${business?1000:500}" minlength="2" required placeholder="Écrivez votre question…"></textarea><button type="submit" aria-label="Envoyer">${icon('arrow')}</button></form></div></div>
 <aside class="assistant-context"><section class="assistant-context-card"><h3>${business?'Dossiers récents':'Accès rapides'}</h3>${details}</section>
 <section class="assistant-context-card"><p>${business?'Vous cherchez comment utiliser une fonction ?':'Vous cherchez une réponse sur une commande ou un partenaire ?'}</p><button class="secondary" data-view="${business?'assistant':'chatbot'}">${business?'FAQ intelligente':'Chatbot métier'}</button></section></aside></div>`,title);
 paintAssistantThread();
 const form=app.querySelector('#assistant-form');
 const input=app.querySelector('#assistant-question');
 const updateScope=()=>{
  const scope=app.querySelector('#assistant-scope');if(!scope)return;
  const launch=recent.find(l=>l.id===assistantContextLaunch);
  scope.textContent=assistantContextLaunch?`Dossier sélectionné : ${launch?.order_ref||launch?.name||'dossier ouvert'}`:'Vous pouvez préciser la référence d’un dossier dans votre question.';
 };
 updateScope();
 input.addEventListener('keydown',event=>{
  if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();form.requestSubmit()}
 });
 form.addEventListener('submit',ev=>{ev.preventDefault();askGuide(input.value).then(updateScope)});
 app.querySelectorAll('[data-assistant-question]').forEach(b=>b.addEventListener('click',()=>askGuide(b.dataset.assistantQuestion).then(updateScope)));
 app.querySelector('#assistant-reset').addEventListener('click',()=>{
  assistantThreads[view]=[];
  if(business){assistantConversation=null;assistantContextLaunch=null}
  else guideContextLaunch=null;
  updateScope();paintAssistantThread();input.focus();
 });
 app.querySelectorAll('[data-assistant-launch]').forEach(b=>b.addEventListener('click',()=>{
  if(form.dataset.busy==='1')return;
  assistantContextLaunch=b.dataset.assistantLaunch;assistantConversation=null;updateScope();input.focus();
 }));
}
