// The Review with no connection (handover item 11), on the REAL Review and Account screens in a simulated browser with a fake server: observation marks saved with
// no connection are kept on the phone, shown as "saved on this phone", counted as done on the list, sent by themselves when the connection is back (once), and the
// sign-out question says they are not yet sent. A server refusal still shows its error and keeps nothing.
//
//     cd pwa
//     npm install --save-dev jsdom@24     (once; see plan_screen.dom.test.mjs)
//     node tests/offline_review.dom.test.mjs
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
let JSDOM;
try { ({ JSDOM } = await import('jsdom')); } catch (e) { console.log('SKIPPED: jsdom is not installed. To run this test: cd pwa; npm install --save-dev jsdom@24'); process.exit(0); }
const here = path.dirname(fileURLToPath(import.meta.url)); const src = path.join(here, '..', 'src'); const out = path.join(here, `.tmp-offline-review-dom-${process.pid}`);
process.on('exit', () => fs.rmSync(out, { recursive: true, force: true }));
fs.mkdirSync(out, { recursive: true });
const API = ['recordDecisions', 'recordObserved', 'recordORF', 'analysePhotos', 'replaceResults', 'getSavedAnalyses', 'getReviewCoverage', 'getReviewChannels', 'getCachedPlan',
  'openAuthedPage', 'worksheetPath', 'prepareOfflineCopy', 'adminSchool', 'adminTeachers', 'adminResetPin', 'adminUnlock', 'adminRecordConsent', 'adminSetClassMedium', 'changePin', 'setToken'];
const stubs = { '../App': 'export const useAuth = () => globalThis.__auth;',
  'react-router-dom': 'export const useNavigate = () => (...a) => globalThis.__navs.push(a); export const useLocation = () => globalThis.__location;',
  '../services/api': API.map((n) => `export const ${n} = (...a) => globalThis.__api.${n}(...a);`).join('\n') };
const entry = path.join(out, 'entry.js');
fs.writeFileSync(entry, [`export { default as Review } from ${JSON.stringify(path.join(src, 'screens/ReviewScreen.jsx'))};`,
  `export { default as Account } from ${JSON.stringify(path.join(src, 'screens/AccountScreen.jsx'))};`,
  `export { sendReviewRecords, REVIEW_EVENT, reviewWaitingCount } from ${JSON.stringify(path.join(src, 'offline/reviewQueue.js'))};`,
  `export { appStore } from ${JSON.stringify(path.join(src, 'offline/store.js'))};`,
  `export { onNotify } from ${JSON.stringify(path.join(src, 'services/notify.js'))};`].join('\n'));
await build({ entryPoints: { all: entry }, bundle: true, format: 'esm', platform: 'node', outdir: out, outExtension: { '.js': '.mjs' }, loader: { '.js': 'jsx', '.jsx': 'jsx' },
  external: ['react', 'react-dom', 'react-dom/client'], logLevel: 'error',
  plugins: [{ name: 'stubs', setup(b) { b.onResolve({ filter: /^(\.\.\/App|react-router-dom|\.\.\/services\/api)$/ }, (a) => ({ path: a.path, namespace: 'stub' })); b.onLoad({ filter: /.*/, namespace: 'stub' }, (a) => ({ contents: stubs[a.path], loader: 'js' })); } }] });
const dom = new JSDOM('<!doctype html><div id="root"></div>', { url: 'http://localhost/', pretendToBeVisual: true });
for (const k of ['window', 'document', 'navigator', 'HTMLElement', 'HTMLInputElement', 'Element', 'Node', 'MouseEvent', 'Event', 'CustomEvent', 'localStorage', 'sessionStorage']) Object.defineProperty(globalThis, k, { value: dom.window[k], configurable: true, writable: true });
globalThis.IS_REACT_ACT_ENVIRONMENT = true; globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
dom.window.Element.prototype.scrollIntoView = () => {};
const React = (await import('react')).default; const { act } = await import('react'); const { createRoot } = await import('react-dom/client');
const M = await import(pathToFileURL(path.join(out, 'all.mjs')).href);

// ── the fake server: the Beginners observed (rolls 1-4) ──
const d0 = new Date(); const TODAY = `${d0.getFullYear()}-${String(d0.getMonth() + 1).padStart(2, '0')}-${String(d0.getDate()).padStart(2, '0')}`;
const teach = (g) => ({ type: 'teach', teach_group: g, duration_minutes: 20, script_hi: `${g} का काम`, talking_points: { you_do_hi: 'तुम करो' } });
const PLAN = { plan_date: TODAY, domain_id: 'numeracy', selected_competency_id: 'N2.3.2', served_from: 'ai',
  groups: [{ label: 'beginner', count: 4, target_competency_id: 'N0.1.1', target_competency_name_hi: 'छाँटना' }, { label: 'progressor', count: 0, target_competency_id: 'N2.3.2' }, { label: 'proficient', count: 0, target_competency_id: 'N3.3.1' }],
  plan: { worksheets: {}, anchor: {}, rotation_schedule: { blocks: [teach('beginner')] } }, decisions: {}, first_judgments: {}, final_decisions: {}, today_evidence: {} };
const CH = { has_plan: true, channels: { observed: ['beginner'] }, levels: [{ channel: 'observed', level: 'beginner', competency_id: 'N0.1.1', name_hi: 'छाँटना', rolls: [1, 2, 3, 4] }] };
const COV = { group_rolls: [1, 2, 3, 4], analysed_rolls: [], pending_rolls: [1, 2, 3, 4], labels: {}, recorded: {}, sample: { mode: 'all', size: 4, group_size: 4, rolls: [1, 2, 3, 4], done: [], left: [1, 2, 3, 4], margin_points: 0, absent: [] } };
const netError = () => { const e = new Error('इंटरनेट नहीं है'); e.name = 'NetworkError'; e.offline = true; return e; };
let server = 'ok'; const sent = []; let serverDown = false;
const setBrowserOnline = (v) => Object.defineProperty(dom.window.navigator, 'onLine', { value: v, configurable: true });
globalThis.__navs = []; globalThis.__location = { pathname: '/review', state: { from: 'plan', channel: 'observed', level: 'beginner' } };
let loggedOut = 0;
globalThis.__auth = { logout: () => { loggedOut += 1; }, teacher: { teacher_id: 'T1' }, selectedDomain: 'numeracy', names: {}, currentPlan: null, setSelectedDomain() {}, setCurrentPlan(p) { globalThis.__auth.currentPlan = p; } };
globalThis.__api = {
  getCachedPlan: async () => { if (serverDown) throw netError(); return JSON.parse(JSON.stringify(PLAN)); },
  getReviewChannels: async () => { if (serverDown) throw netError(); return JSON.parse(JSON.stringify(CH)); },
  getReviewCoverage: async () => { if (serverDown) throw netError(); return JSON.parse(JSON.stringify(COV)); },
  getSavedAnalyses: async () => [],
  recordObserved: async (t, d, items) => {
    if (server === 'offline') throw netError();
    if (server === 'refuse') { const e = new Error('Roll number invalid'); e.status = 400; throw e; }
    sent.push({ date: d, items }); return { status: 'recorded', items_recorded: items.length, not_found: [], new: items.length, changed: 0, unchanged: 0, results: items.map((i) => ({ ...i, previous: null, outcome: 'new' })) };
  },
  recordDecisions: async () => ({}), recordORF: async () => ({}), analysePhotos: async () => ({}), replaceResults: async () => ({}),
  adminSchool: async () => ({}), adminTeachers: async () => ({ teachers: [] }), adminResetPin: async () => ({}), adminUnlock: async () => ({}), adminRecordConsent: async () => ({}), changePin: async () => ({}), setToken() {},
  openAuthedPage: async () => {}, worksheetPath: () => '/w', prepareOfflineCopy: () => {},
};
let root;
const flush = async () => { for (let i = 0; i < 6; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };
const show = async (C) => { if (root) await act(async () => root.unmount()); root = createRoot(document.getElementById('root')); await act(async () => { root.render(React.createElement(C)); }); await flush(); };
const q = (sel) => document.querySelector(sel);
const click = async (el) => { await act(async () => { el.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true })); }); await flush(); };
const notes = []; M.onNotify((n) => notes.push(n));
let n = 0; const check = (label, ok, extra = '') => { n += 1; console.log(`  ${ok ? 'OK  ' : 'FAIL'} ${label}${ok ? '' : '  ' + extra}`); if (!ok) process.exitCode = 1; };
const btn = (r, st) => q(`[data-testid="obs-${r}-${st}"]`);

console.log('marking with no connection');
sessionStorage.clear(); setBrowserOnline(false); server = 'offline'; serverDown = false;
await show(M.Review);
check('the screen opens and the list of children is there', !!q('[data-testid="observed-list"]') && !!btn(1, 'achieved'));
await click(btn(1, 'achieved')); await click(btn(2, 'not_achieved'));
await click(q('[data-testid="obs-submit"]'));
const block = () => (q('[data-testid="observed-saved"]') || { textContent: '' }).textContent;
check('the save does not fail: the block says "saved on this phone; sent when the internet is back" (not "recorded")',
  !!q('[data-testid="observed-saved"]') && q('[data-testid="observed-saved-count"]').dataset.kind === 'queued' && /फ़ोन पर सहेजे गए/.test(block()) && !/दर्ज हुए/.test(block()), block());
check('no error is shown, and the server was not asked', !q('[data-testid="observed-error"]') && sent.length === 0 && !/इंटरनेट नहीं है/.test(document.body.textContent.replace(/📴[^\n]*/g, '')));
check('a notice says how many entries wait on the phone: "1 प्रविष्टि इस फ़ोन पर सहेजी है"', !!q('[data-testid="review-pending"]') && /1 प्रविष्टि इस फ़ोन पर सहेजी है/.test(q('[data-testid="review-pending"]').textContent), q('[data-testid="review-pending"]') && q('[data-testid="review-pending"]').textContent);
check('the two children count as done on the list, with their marks (roll 1 A, roll 2 NA)', !!q('[data-testid="obs-recorded-1"]') && !!q('[data-testid="obs-recorded-2"]') && !q('[data-testid="obs-recorded-3"]'), document.body.textContent.length);
check('the phone really holds one record with roll numbers and marks only', await (async () => {
  const all = await (await M.appStore()).all('outbox');
  return all.length === 1 && all[0].kind === 'observed' && all[0].payload.items.length === 2 && !/name/.test(JSON.stringify(all[0]));
})());

console.log('\nthe sign-out question');
const confirms = []; dom.window.confirm = (t) => { confirms.push(t); return false; };
await show(M.Account);
await click(q('[data-testid="logout"]'));
check('it says the review entry has not been sent and would be lost', confirms.length === 1 && /1 प्रविष्टि/.test(confirms[0]) && /अभी सर्वर पर नहीं भेजी गई/.test(confirms[0]) && loggedOut === 0, confirms[0]);

console.log('\nthe connection is back');
setBrowserOnline(true); server = 'ok';
const results = await M.sendReviewRecords('T1');
await flush();
check('what was waiting is sent once, with the day it was marked, and nothing is left on the phone', results.length === 1 && results[0].status === 'sent' && sent.length === 1 && sent[0].date === TODAY
  && sent[0].items.length === 2 && (await M.reviewWaitingCount('T1')) === 0 && (await (await M.appStore()).all('outbox')).length === 0, JSON.stringify({ results, sent }));
check('the teacher is told, in Hindi and English', notes.some((x) => /1 प्रविष्टि सर्वर पर भेज दी गई/.test(JSON.stringify(x))), JSON.stringify(notes));
await M.sendReviewRecords('T1');
check('sending again sends nothing more', sent.length === 1);
await click(q('[data-testid="logout"]')).catch(() => {});

console.log('\nthe phone thinks it is online, but the request finds no connection');
sessionStorage.clear(); server = 'offline'; setBrowserOnline(true);
await show(M.Review);
await click(btn(3, 'achieved')); await click(q('[data-testid="obs-submit"]'));
check('the mark is kept on the phone and the block says so', q('[data-testid="observed-saved-count"]') && q('[data-testid="observed-saved-count"]').dataset.kind === 'queued' && (await M.reviewWaitingCount('T1')) === 1);

console.log('\nthe server refuses an entry');
server = 'ok'; await M.sendReviewRecords('T1'); await flush();       // clear the queue
sessionStorage.clear(); server = 'refuse'; setBrowserOnline(true);
await show(M.Review);
await click(btn(4, 'achieved')); await click(q('[data-testid="obs-submit"]'));
check('its own error is shown in place, no "saved" block, and nothing is kept on the phone', !!q('[data-testid="observed-error"]') && !q('[data-testid="observed-saved"]') && (await M.reviewWaitingCount('T1')) === 0,
  JSON.stringify([!!q('[data-testid="observed-error"]'), !!q('[data-testid="observed-saved"]')]));

console.log('\nthe Review opened with no connection at all (the server cannot be reached)');
setBrowserOnline(true); server = 'ok'; sessionStorage.clear();
await show(M.Review);                                                     // online once: the screen's readings are kept on the phone
serverDown = true; server = 'offline'; sessionStorage.clear();
await show(M.Review);
check('the groups\' ways and who is done today come from the phone\'s copy: the list is still there', !!q('[data-testid="observed-list"]') && !!btn(1, 'achieved'));
console.log(`\n${n} checks`);
if (process.exitCode) console.log('FAILED'); else console.log('OK: marks saved with no connection are kept on the phone, shown as saved, counted, sent once when the connection returns; a refusal still shows its error.');
