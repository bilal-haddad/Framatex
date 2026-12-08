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
