// The session fix (25 Nov) on the REAL app in a simulated browser with a fake server: a session that ends keeps the plans and the waiting entries and shows a banner (not
// the sign-in screen, which is no use with no signal); she can sign in again from it, or go back to the phone as it was; the same teacher's plans stay, another teacher's go;
// a session in use is renewed without removing anything.
//
//     cd pwa
//     npm install --save-dev jsdom@24     (once; see plan_screen.dom.test.mjs)
//     node tests/session.dom.test.mjs
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
let JSDOM;
try { ({ JSDOM } = await import('jsdom')); } catch (e) { console.log('SKIPPED: jsdom is not installed. To run this test: cd pwa; npm install --save-dev jsdom@24'); process.exit(0); }
const here = path.dirname(fileURLToPath(import.meta.url)); const src = path.join(here, '..', 'src'); const out = path.join(here, `.tmp-session-dom-${process.pid}`);
process.on('exit', () => fs.rmSync(out, { recursive: true, force: true }));
fs.mkdirSync(out, { recursive: true });
const entry = path.join(out, 'entry.js');
fs.writeFileSync(entry, [`export { default as App } from ${JSON.stringify(path.join(src, 'App.jsx'))};`,
  `export { appStore } from ${JSON.stringify(path.join(src, 'offline/store.js'))};`,
  `export { resetSessionThrottle } from ${JSON.stringify(path.join(src, 'services/session.js'))};`].join('\n'));
await build({ entryPoints: { all: entry }, bundle: true, format: 'esm', platform: 'node', outdir: out, outExtension: { '.js': '.mjs' }, loader: { '.js': 'jsx', '.jsx': 'jsx' },
  external: ['react', 'react-dom', 'react-dom/client', 'react-router-dom', 'react-router'], logLevel: 'error', define: { 'import.meta.env.VITE_DEMO_HINT': '"false"' } });
const dom = new JSDOM('<!doctype html><div id="root"></div>', { url: 'http://localhost/', pretendToBeVisual: true });
for (const k of ['window', 'document', 'navigator', 'HTMLElement', 'HTMLInputElement', 'Element', 'Node', 'MouseEvent', 'KeyboardEvent', 'Event', 'CustomEvent', 'localStorage', 'sessionStorage']) Object.defineProperty(globalThis, k, { value: dom.window[k], configurable: true, writable: true });
globalThis.IS_REACT_ACT_ENVIRONMENT = true; globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
dom.window.Element.prototype.scrollIntoView = () => {}; dom.window.scrollTo = () => {}; globalThis.scrollTo = () => {};
dom.window.matchMedia = dom.window.matchMedia || (() => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
const React = (await import('react')).default; const { act } = await import('react'); const { createRoot } = await import('react-dom/client');
const M = await import(pathToFileURL(path.join(out, 'all.mjs')).href);

// ── the fake server ──
let mode = 'ok'; const seen = [];
const profile = (id) => ({ teacher_id: id, school_code: 'S', enrolled_grades: ['grade_1'], total_children: 5, role: 'teacher', must_change_pin: false, is_demo: false, consent_needed: false });
const json = (status, body) => ({ ok: status < 400, status, statusText: String(status), json: async () => body, clone() { return this; }, text: async () => JSON.stringify(body), blob: async () => new Blob(['x']), headers: { get: () => null } });
let loginAs = 'T1';
let handler = null;
globalThis.fetch = async (url, opts = {}) => {
  const u = String(url); seen.push(`${(opts.method || 'GET')} ${u}`);
  if (handler) { const r = handler(u, opts); if (r) return r; }
  if (u.startsWith('/health')) return json(200, {});
  if (u.includes('/api/auth/login')) return json(200, { ...profile(loginAs), token: `token-of-${loginAs}`, expires_in_hours: 168 });
  if (mode === 'expired') return json(401, { detail: { code: 'expired', message: 'Your session has ended. Please sign in again.' } });
  if (u.includes('/api/auth/refresh')) return json(200, { ...profile('T1'), renewed: true, token: 'renewed-token', expires_in_hours: 168 });
  if (u.includes('/api/review/observed')) return json(200, { status: 'recorded', items_recorded: 1, not_found: [], results: [] });
  return json(404, { detail: 'not found in the test' });
};
let root;
const flush = async () => { for (let i = 0; i < 6; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };
const q = (sel) => document.querySelector(sel);
const click = async (el) => { await act(async () => { el.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true })); }); await flush(); };
const type = async (el, value) => { await act(async () => { Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value').set.call(el, value); el.dispatchEvent(new dom.window.Event('input', { bubbles: true })); }); await flush(); };
const mount = async () => { if (root) await act(async () => root.unmount()); document.body.innerHTML = '<div id="root"></div>'; root = createRoot(document.getElementById('root')); await act(async () => { root.render(React.createElement(M.App)); }); await flush(); };
let n = 0; const check = (label, ok, extra = '') => { n += 1; console.log(`  ${ok ? 'OK  ' : 'FAIL'} ${label}${ok ? '' : '  ' + extra}`); if (!ok) process.exitCode = 1; };
const store = await M.appStore();
const seed = async (token, owner) => {
  localStorage.clear(); sessionStorage.clear(); M.resetSessionThrottle();
  localStorage.setItem('ankur_token', token); localStorage.setItem('ankur_owner', owner); localStorage.setItem('ankur_teacher', JSON.stringify(profile(owner)));
  await store.clear('prepared'); await store.clear('meta'); await store.clear('outbox');
  await store.set('prepared', 'numeracy|45|N2.3.2', { plan: 'a prepared plan' });
  await store.set('outbox', 'review|observed|2026-11-25', { review: true, key: 'review|observed|2026-11-25', kind: 'observed', teacher_id: owner, date: '2026-11-25',
    payload: { items: [{ roll_number: 1, competency_id: 'N0.1.1', status: 'achieved' }] }, saved_at: '2026-11-25T10:00:00.000Z' });
};
const copies = async () => ({ prepared: (await store.keys('prepared')).length, outbox: (await store.keys('outbox')).length });

console.log('the session has ended (a week with no renewal)');
await seed('old-token', 'T1'); mode = 'expired';
await mount();
check('the app is NOT replaced by the sign-in screen: a banner says the sign-in ended, and the plans and saved entries are safe',
  !!q('[data-testid="session-expired"]') && !q('[data-testid="employee-code"]') && /सुरक्षित/.test(q('[data-testid="session-expired"]').textContent), document.body.textContent.slice(0, 120));
check('...the plans prepared on the phone and the entries waiting to be sent are still there', JSON.stringify(await copies()) === '{"prepared":1,"outbox":1}', JSON.stringify(await copies()));
check('...and the token is kept (nothing signed her out)', localStorage.getItem('ankur_token') === 'old-token');

console.log('\nshe signs in again from the banner');
await click(q('[data-testid="session-signin"]'));
check('the sign-in screen opens, with a way back to the phone as it was', !!q('[data-testid="employee-code"]') && !!q('[data-testid="session-back"]'));
await click(q('[data-testid="session-back"]'));
check('"back": the banner and the app again, nothing lost', !!q('[data-testid="session-expired"]') && !q('[data-testid="employee-code"]') && (await copies()).prepared === 1);
await click(q('[data-testid="session-signin"]'));
mode = 'ok'; loginAs = 'T1';
await type(q('[data-testid="employee-code"]'), 'MPT101'); await type(q('#password'), '4826'); await click(q('[data-testid="login-submit"]')); await flush();
check('signing in as the SAME teacher: the banner is gone, the new token is stored', !q('[data-testid="session-expired"]') && !q('[data-testid="employee-code"]') && localStorage.getItem('ankur_token') === 'token-of-T1', localStorage.getItem('ankur_token'));
check('...her prepared plans are kept', (await copies()).prepared === 1, JSON.stringify(await copies()));
check('...and the entries that were waiting are sent at once (and removed from the phone)', seen.some((s) => s.includes('/api/review/observed')) && (await copies()).outbox === 0, JSON.stringify([seen.filter((s) => s.includes('review')), await copies()]));

console.log('\nanother teacher signs in on the phone');
await seed('old-token', 'T1'); mode = 'expired'; await mount();
await click(q('[data-testid="session-signin"]'));
mode = 'ok'; loginAs = 'T2'; seen.length = 0;
await type(q('[data-testid="employee-code"]'), 'MPT102'); await type(q('#password'), '4826'); await click(q('[data-testid="login-submit"]')); await flush();
check('the first teacher\'s prepared plans are removed (never shown to the next one)', (await copies()).prepared === 0 && localStorage.getItem('ankur_owner') === 'T2', JSON.stringify(await copies()));
check('...and her unsent entries are removed too, not sent as the other teacher', (await copies()).outbox === 0 && !seen.some((s) => s.includes('/api/review/observed')), JSON.stringify(seen.slice(-6)));

console.log('\na session in use is renewed');
await seed('old-token', 'T1'); mode = 'ok'; seen.length = 0;
await mount();
check('opened online: a renewal is asked for (POST /api/auth/refresh)', seen.includes('POST /api/auth/refresh'), JSON.stringify(seen.slice(0, 8)));
check('...the token is replaced, and NOTHING on the phone is removed', localStorage.getItem('ankur_token') === 'renewed-token' && (await copies()).prepared === 1, localStorage.getItem('ankur_token'));
check('...she is not shown any notice of it', !q('[data-testid="session-expired"]'));

console.log('\nthe password was changed or reset: the old rule still applies');
await seed('old-token', 'T1');
handler = (u) => (u.startsWith('/health') ? null : (u.includes('/api/auth/login') ? null : json(401, { detail: { code: 'pin_changed', message: 'Your PIN was changed. Please sign in again.' } })));
await mount();
check('the session ends at once: the sign-in screen, no banner, and the copies on the phone are removed', !!q('[data-testid="employee-code"]') && !q('[data-testid="session-expired"]') && (await copies()).prepared === 0, JSON.stringify(await copies()));
console.log(`\n${n} checks`);
if (process.exitCode) console.log('FAILED'); else console.log('OK: an ended session keeps the plans and the waiting entries and asks her to sign in again; renewal removes nothing; a password change still ends it at once.');
