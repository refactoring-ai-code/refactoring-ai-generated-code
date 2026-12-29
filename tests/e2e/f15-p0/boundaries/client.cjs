const ts = require('/opt/genesis/jsts/node_modules/typescript');
const fs = require('node:fs');
const { JSDOM } = require('jsdom');
const dom = new JSDOM('<div id="root"></div>');
global.window = dom.window;
global.document = dom.window.document;
const React = require('react');
const { createRoot } = require('react-dom/client');
const assert = require('node:assert/strict');
const candidate = process.argv[4] === 'candidate';
const source = fs.readFileSync(candidate ? 'Candidate.tsx' : 'Score.tsx','utf8');
const js = ts.transpileModule(source, {compilerOptions:{
  jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022
}}).outputText;
fs.writeFileSync('Score.cjs', js);
const {Score} = require('./Score.cjs');
const send = global.fetch;
let called = false;
let validResponse = false;
global.fetch = async path => {
  assert.equal(path, '/api/score');
  called = true;
  const response = await send('http://127.0.0.1:' + process.argv[2] + path);
  const payload = await response.clone().json();
  validResponse = response.status === 200 &&
    response.headers.get('content-type') === 'application/json' &&
    Number.isSafeInteger(payload) && payload >= 0;
  return response;
};
(async () => {
  const root = createRoot(document.getElementById('root'));
  root.render(React.createElement(Score));
  for (let n=0; n<100; n++) {
    const value = document.querySelector('output')?.textContent;
    const settled = document.querySelector('output')?.getAttribute('aria-busy') === 'false';
    if (called && (candidate ? settled : value && value !== 'Unavailable')) break;
    await new Promise(resolve => setTimeout(resolve, 20));
  }
  assert.ok(called);
  const value = document.querySelector('output').textContent;
  if (candidate) assert.equal(document.querySelector('output').getAttribute('aria-busy'), 'false');
  assert.equal(value, process.argv[3] === 'True' ? '0' : candidate ? 'Unavailable' : 'wrong');
  assert.equal(validResponse, process.argv[3] === 'True');
  console.log(process.argv[3] === 'True' ? 'PASS React/Python HTTP' :
    candidate ? 'PASS React candidate rejects invalid payload' :
    'PASS negative control exposes incorrect original rendering');
  root.unmount();
  dom.window.close();
})().catch(e => {console.error(e); process.exitCode = 1;});
