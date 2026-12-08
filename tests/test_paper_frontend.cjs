const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('static/paper.js','utf8');
const ctx={console};vm.createContext(ctx);vm.runInContext(source,ctx);
const valid='12345678-1234-1234-1234-123456789abc';
assert.strictEqual(vm.runInContext(`paperTargetFromHash('#/launch/${valid}')`,ctx),valid);
assert.strictEqual(vm.runInContext(`paperTargetFromHash('#/passport/${valid}')`,ctx),valid);
assert.strictEqual(vm.runInContext(`paperTargetFromHash('#/launch/${valid}/other')`,ctx),null);
assert.strictEqual(vm.runInContext(`paperTargetFromHash('#/launch/nope')`,ctx),null);
const html=vm.runInContext(`(()=>{state={detail:{id:'${valid}',folders:[{can_read:true,documents:[{title:'Doc A',latest:{id:'v1',number:1}}]}]}};e=x=>String(x);return renderPaper()})()`,ctx);
// Le passeport documentaire est renommé « Intégrité de la version » ; « passeport » est réservé au QR mobile.
assert(html.includes('papier') && html.includes('Intégrité de la version') && !/passeport/i.test(html));
assert(html.includes('data-paper-version="v1"'));
assert(source.includes('order-passport'));
assert(source.includes('async function paperSavedQR()'));
assert(source.includes('/autonomous-passport/saved`'));
assert(source.includes('Actualiser le QR'));
assert(source.includes('Télécharger le QR PNG') || source.includes('passeport-commande.png'));
assert(source.includes('paper-offline-print'));
assert(source.includes('QR dynamique sécurisé'));
const businessMemory=fs.readFileSync('static/business-memory.js','utf8');
assert(businessMemory.includes("addEventListener('click',paperSavedQR)"), 'le bouton principal ouvre le QR autonome enregistré');
async function paperUiScenario(savedValue, canGenerate, method) {
  let rendered='';
  const response={saved:savedValue.saved,can_generate:canGenerate,launch_id:valid,...savedValue};
  const options={can_generate:canGenerate,revision:'2026-12-08T00:00:00Z',saved_fields:savedValue.fields||[],fields:[{key:'order_ref',label:'Commande',value:'FT-1',available:true,default:true}]};
  const scenario={console,state:{detail:{id:valid}},e:String,niceDate:String,api:async path=>path.endsWith('/saved')?response:options,
    modal:(title,html)=>{rendered=html},closeModal(){},showErr(error){throw error},
    overlay:{querySelector(selector){const id=selector.slice(1);if(!rendered.includes(`id="${id}"`))return null;return {addEventListener(){},set onclick(_handler){}}},querySelectorAll(){return []}},
    window:{open(){return null}},FileReader:function(){}};
  vm.createContext(scenario);
  vm.runInContext(source,scenario);
  await vm.runInContext(method==='options'?'paperAutonomous()':'paperSavedQR()',scenario);
  return rendered;
}
(async()=>{
  // Four role/state combinations: administrator can create/update; read-only technician can only view a saved QR.
  const adminEmpty=await paperUiScenario({saved:false},true,'saved');
  assert(adminEmpty.includes('Générer et enregistrer le QR'));
  const technicianEmpty=await paperUiScenario({saved:false},false,'saved');
  assert(technicianEmpty.includes('Aucun QR autonome n’a encore été enregistré'));
  assert(!technicianEmpty.includes('autonomous-generate')&&!technicianEmpty.includes('autonomous-pdf'));
  const adminSaved=await paperUiScenario({saved:true,fields:['order_ref'],generated_at:'2026-12-08T00:00:00Z',fingerprint:'abc',stale:false,payload:'FT-1',png_url:'/qr.png',pdf_url:'/qr.pdf'},true,'saved');
  assert(adminSaved.includes('paper-offline-refresh')&&adminSaved.includes('Télécharger le QR PNG'));
  const technicianSaved=await paperUiScenario({saved:true,fields:['order_ref'],generated_at:'2026-12-08T00:00:00Z',fingerprint:'abc',stale:false,payload:'FT-1',png_url:'/qr.png',pdf_url:'/qr.pdf'},false,'saved');
  assert(!technicianSaved.includes('paper-offline-refresh'));
  assert(technicianSaved.includes('Télécharger le QR PNG')&&technicianSaved.includes('paper-offline-print'));
  const technicianOptions=await paperUiScenario({saved:false},false,'options');
  assert(technicianOptions.includes('type="checkbox"')&&technicianOptions.includes('disabled'));
  assert(!technicianOptions.includes('id="autonomous-generate"')&&!technicianOptions.includes('id="autonomous-pdf"'));
  console.log('Passeport QR : admin/technicien, QR présent/absent, droits et fenêtre sans erreur OK');
})().catch(error=>{console.error(error);process.exitCode=1});
// Messages compréhensibles pour un QR introuvable / non autorisé (jamais l'écran précédent).
let mounted='';const problemCtx={console,mount:h=>{mounted=h},e:v=>String(v),navigate:()=>{},app:{querySelector:()=>({addEventListener(){},set onclick(f){}})}};
vm.createContext(problemCtx);vm.runInContext(source,problemCtx);
for(const [status,title] of [[404,'Dossier introuvable'],[403,'Accès non autorisé'],[401,'Connexion requise'],[undefined,'momentanément indisponible']]){
  mounted='';vm.runInContext(`paperPassportProblem('${valid}',${status?`{status:${status}}`:'new Error("réseau")'})`,problemCtx);
  assert(mounted.includes(title)&&mounted.includes('role="alert"'),title);
  assert.strictEqual(mounted.includes('passport-retry'),!status,'« Réessayer » seulement en cas de panne réseau/serveur : '+title);
}
// Vues de l'historique : #/vue/<vue> acceptée par le lien profond, sans élargir le format UUID.
assert(source.includes("/^#\\/vue\\/([a-z-]{2,30})$/"));
const history=fs.readFileSync('static/history-navigation.js','utf8');
for(const needle of ["addEventListener('popstate'","addEventListener('hashchange'","pushState","replaceState","window.fxGoBack","renderLogin = function","hadSession"]) assert(history.includes(needle),needle);
assert(fs.readFileSync('static/index.html','utf8').indexOf('history-navigation.js')>fs.readFileSync('static/index.html','utf8').indexOf('trash.js'),'module historique chargé en dernier');
console.log('Frontend 0.6 : QR, lien profond, intégrité de version, erreurs du passeport et historique OK');
