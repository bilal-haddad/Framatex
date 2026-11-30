const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

async function main() {
  const calls = [];
  const context = vm.createContext({
    operationsDocument: async (...args) => calls.push(args),
    operationsAudit: null,
    document: {addEventListener() {}},
    djActivityModule: null,
    OPS_AUDIT_LABELS: {},
    overlay: {querySelector: () => null},
  });
  vm.runInContext(fs.readFileSync('static/history.js', 'utf8'), context);
  const location = {page: 2, method: 'pdf_ocr'};
  await context.operationsDocument('document', 'version', location);
  assert.deepEqual(calls, [['document', 'version', location]]);
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
