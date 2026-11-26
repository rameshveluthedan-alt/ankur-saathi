// The update notice (26 Nov) on the REAL app in a simulated browser: a server that names a minimum build turns an old phone's sign-in screen into "update now" (with the saved plans and
// entries untouched); a new copy taking over shows a notice that warns when something on screen is unsaved; the marks she has tapped count as unsaved until they are saved.
//
//     cd pwa
//     npm install --save-dev jsdom@24     (once; see plan_screen.dom.test.mjs)
//     node tests/update.dom.test.mjs
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
let JSDOM;
try { ({ JSDOM } = await import('jsdom')); } catch (e) { console.log('SKIPPED: jsdom is not installed. To run this test: cd pwa; npm install --save-dev jsdom@24'); process.exit(0); }
const here = path.dirname(fileURLToPath(import.meta.url)); const src = path.join(here, '..', 'src'); const out = path.join(here, `.tmp-update-dom-${process.pid}`);
process.on('exit', () => fs.rmSync(out, { recursive: true, force: true }));
fs.mkdirSync(out, { recursive: true });
const entry = path.join(out, 'entry.js');
fs.writeFileSync(entry, [`export { default as App } from ${JSON.stringify(path.join(src, 'App.jsx'))};`,
  `export { default as MarkSheets } from ${JSON.stringify(path.join(src, 'components/MarkSheets.jsx'))};`,
  `export { default as UpdateBanner } from ${JSON.stringify(path.join(src, 'components/UpdateBanner.jsx'))};`,
  `export { resetUpdateState, noteResponse } from ${JSON.stringify(path.join(src, 'services/version.js'))};`,
  `export { setUnsaved, resetUnsaved, hasUnsaved } from ${JSON.stringify(path.join(src, 'services/unsaved.js'))};`,
  `export { appStore } from ${JSON.stringify(path.join(src, 'offline/store.js'))};`].join('\n'));
// this copy of the app is build 202611250900
await build({ entryPoints: { all: entry }, bundle: true, format: 'esm', platform: 'node', outdir: out, outExtension: { '.js': '.mjs' }, loader: { '.js': 'jsx', '.jsx': 'jsx' },
  external: ['react', 'react-dom', 'react-dom/client', 'react-router-dom', 'react-router'], logLevel: 'error', define: { 'import.meta.env.VITE_DEMO_HINT': '"false"', __APP_BUILD__: '"202611250900"' } });
const dom = new JSDOM('<!doctype html><div id="root"></div>', { url: 'http://localhost/', pretendToBeVisual: true });
for (const k of ['window', 'document', 'navigator', 'HTMLElement', 'HTMLInputElement', 'Element', 'Node', 'MouseEvent', 'KeyboardEvent', 'Event', 'CustomEvent', 'localStorage', 'sessionStorage']) Object.defineProperty(globalThis, k, { value: dom.window[k], configurable: true, writable: true });
globalThis.IS_REACT_ACT_ENVIRONMENT = true; globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
dom.window.Element.prototype.scrollIntoView = () => {}; dom.window.scrollTo = () => {}; globalThis.scrollTo = () => {};
dom.window.matchMedia = dom.window.matchMedia || (() => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
const React = (await import('react')).default; const { act } = await import('react'); const { createRoot } = await import('react-dom/client');
const M = await import(pathToFileURL(path.join(out, 'all.mjs')).href);

let minimum = null;
const json = (status, body) => ({ ok: status < 400, status, statusText: String(status), json: async () => body, clone() { return this; }, text: async () => JSON.stringify(body), blob: async () => new Blob(['x']),
  headers: { get: (k) => (k.toLowerCase() === 'x-min-client-build' && minimum ? String(minimum) : null) } });
globalThis.fetch = async (url) => (String(url).startsWith('/health') ? json(200, {}) : json(404, { detail: 'not found in the test' }));
let root;
const flush = async () => { for (let i = 0; i < 6; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };
const q = (sel) => document.querySelector(sel);
const click = async (el) => { await act(async () => { el.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true })); }); await flush(); };
const mount = async (el) => { if (root) await act(async () => root.unmount()); document.body.innerHTML = '<div id="root"></div>'; root = createRoot(document.getElementById('root')); await act(async () => { root.render(el); }); await flush(); };
let n = 0; const check = (label, ok, extra = '') => { n += 1; console.log(`  ${ok ? 'OK  ' : 'FAIL'} ${label}${ok ? '' : '  ' + extra}`); if (!ok) process.exitCode = 1; };
const reset = async () => { if (root) { await act(async () => root.unmount()); root = null; } M.resetUpdateState(); M.resetUnsaved(); localStorage.clear(); sessionStorage.clear(); minimum = null; };

console.log('the server asks for a newer app than this phone has (signed out, the sign-in screen)');
await await reset(); minimum = 202611261030;
await mount(React.createElement(M.App));
check('the whole screen says the app needs updating, with an Update button', !!q('[data-testid="update-required"]') && !!q('[data-testid="update-now"]'), document.body.textContent.slice(0, 100));
check('...in Hindi and English', /अपडेट/.test(q('[data-testid="update-required"]').textContent) && /updated/i.test(q('[data-testid="update-required"]').textContent));
check('...and it reassures that plans and saved entries are not removed', /नहीं मिटेंगी/.test(q('[data-testid="update-required"]').textContent));

console.log('\nthe server asks for a build this phone already meets');
await await reset(); minimum = 202611250900;
await mount(React.createElement(M.App));
check('nothing is shown', !q('[data-testid="update-required"]') && !q('[data-testid="update-ready"]'));
await reset();
await mount(React.createElement(M.App));
check('no limit at all: nothing is shown', !q('[data-testid="update-required"]'));

console.log('\na new version is ready');
await reset();
await mount(React.createElement(M.UpdateBanner));
check('nothing before it happens', !q('[data-testid="update-ready"]'));
await act(async () => { window.dispatchEvent(new window.Event('ankur-update-ready')); }); await flush();
check('a notice with a Refresh button', !!q('[data-testid="update-ready"]') && !!q('[data-testid="update-refresh"]'));
check('...nothing unsaved: no warning', !q('[data-testid="update-unsaved"]'));
await act(async () => { M.setUnsaved('review', true); }); await flush();
check('something on screen is unsaved: the notice warns FIRST that photos and unsaved marks will be lost', !!q('[data-testid="update-unsaved"]') && /मिट जाएँगे/.test(q('[data-testid="update-unsaved"]').textContent) && /will be lost/.test(q('[data-testid="update-unsaved"]').textContent));
check('...and says what is safe', /सुरक्षित/.test(q('[data-testid="update-unsaved"]').textContent));
await act(async () => { M.setUnsaved('review', false); }); await flush();
check('saved: the warning goes', !q('[data-testid="update-unsaved"]'));

console.log('\na phone too old, with unsaved work on screen: not blocked until it is saved');
await reset();
await mount(React.createElement(M.UpdateBanner));
await act(async () => { M.setUnsaved('marks', true); window.dispatchEvent(new window.Event('ankur-update-required')); }); await flush();
check('a notice with the warning, NOT the full-screen block', !!q('[data-testid="update-required-notice"]') && !q('[data-testid="update-required"]') && !!q('[data-testid="update-unsaved"]'));
await act(async () => { M.setUnsaved('marks', false); }); await flush();
check('once nothing is left to lose, the full-screen block appears', !!q('[data-testid="update-required"]') && !q('[data-testid="update-required-notice"]'));

console.log('\nmarks she has tapped are unsaved until saved');
await reset();
const sheet = { required_count: 2, problems: [{ number: 1, problem_hi: '2+2', answer: '4' }, { number: 2, problem_hi: '3+3', answer: '6' }] };
await mount(React.createElement(M.MarkSheets, { teacherId: 'T1', date: '2026-11-26', domain: 'numeracy', level: 'progressor', competencyId: 'N2.3.2', sheet, mistakes: [], rolls: [1, 2] }));
check('opening the screen alone is not unsaved work', M.hasUnsaved() === false);
await click(q('[data-testid="mark-child-1"]'));
await click(q('[data-testid="mk-1-1-right"]'));
check('a mark tapped and not saved counts as unsaved', M.hasUnsaved() === true);
await mount(React.createElement('div', null, 'the screen was left'));
check('leaving the screen clears it', M.hasUnsaved() === false);

console.log(`\n${n} checks`);
if (process.exitCode) console.log('FAILED'); else console.log('OK: an old phone is asked to update (never losing saved plans or entries); a new version shows a notice that warns about unsaved work.');
