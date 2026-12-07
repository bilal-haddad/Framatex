'use strict';
const fs=require('fs'),assert=require('node:assert/strict');
const vm=require('node:vm');
const app=fs.readFileSync('static/app.js','utf8');
const assistant=fs.readFileSync('static/assistant.js','utf8');
const html=fs.readFileSync('static/index.html','utf8');
const css=fs.readFileSync('static/design-019.css','utf8');
const workspace=fs.readFileSync('static/workspace.js','utf8');
assert(html.includes('/assets/design-019.css'));
assert(!html.includes('/assets/design-018.css'));
assert(html.includes('/assets/assistant.js'));
assert(html.includes('content="#ffffff"'));
assert(css.includes('--bg:#ffffff'));
assert(css.includes('background:#fff'));
assert(css.includes('--blue:#125feb'));
assert(css.includes('@media(max-width:760px)'));
assert(css.includes('prefers-reduced-motion'));
assert(app.includes('class="home-grid"'));
assert(app.includes('class="command-hero"'));
assert(app.includes('class="executive-grid"'));
assert(app.includes('class="home-rail"'));
assert(app.includes('data-view="${view}"'));
assert(app.includes("['assistant','compass','FAQ intelligente']"));
assert(app.includes("['chatbot','chat','Chatbot métier']"));
assert(assistant.includes('function assistantPage()'));
assert(assistant.includes("'/api/assistant/chat?business_only=true'"));
assert(assistant.includes("'/api/assistant/faq'"));
assert(assistant.includes("'/api/assistant/faq/catalog'"));
assert(assistant.includes('data-assistant-source'));
assert(assistant.includes('resetAssistant()'));
assert(assistant.includes('e(item.text)'));
assert(assistant.includes('e(source.entry.label)'));
assert(assistant.includes('assistantThread'));
assert(assistant.includes('guideNavigation'));
assert(assistant.includes('e(response.answer)'));
assert(assistant.includes("business?'Chatbot métier':'FAQ intelligente'"));
assert(assistant.includes('assistantFaqCatalog'));
assert(workspace.includes('function openGuideDrawer()'));
const renderContext=vm.createContext({
 icon:()=>'',e:value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;'),
});
vm.runInContext(assistant,renderContext);
const rendering=renderContext.assistantResponseContent({
 title:'Framatex Assist',
 citations:[{id:'S1',label:'Dossier <source>'}],
 sections:[
  {title:'Comparaison',comparison:true,items:[{source_id:'S1',order:{
   reference:'REF <test>',name:'Dossier',status:'En cours',fields:{Quantité:'1800'},
  }}]},
  {title:'Complétude',items:[{source_id:'S1',heading:'Calcul <du besoin>',status:'missing',detail:'Sous-dossier jaune'}]},
  {title:'Étapes',ordered:true,items:[{source_id:'S1',text:'Vérifier la version'}]},
 ],
});
assert.match(rendering,/<table class="assistant-comparison">/);
assert.match(rendering,/<th scope="row"><strong>REF &lt;test>/);
assert.match(rendering,/data-status="missing">Manquant/);
assert.match(rendering,/<ol class="assistant-answer-steps">/);
assert.match(rendering,/data-assistant-source="0"/);
assert(!rendering.includes('<source>')&&!rendering.includes('<du besoin>'));
console.log('Framatex 0.20: FAQ intelligente, chatbot séparé, accessibilité et citations OK');
