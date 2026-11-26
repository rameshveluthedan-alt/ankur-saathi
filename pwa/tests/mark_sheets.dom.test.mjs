// The teacher marks the worksheets herself (handover item 25) on the REAL Review screen in a simulated browser with a fake server: the photo way stays the default and
// the marking way is an option; a child's sheet is marked problem by problem, a wrong answer takes a mistake from the skill's list (or 'copied', or a slip); saving needs
// every core problem marked; with no connection the sheet is kept on the phone and counted as done; a sheet that cannot be marked this way (a writing task) does not offer it.
//
//     cd pwa
//     npm install --save-dev jsdom@24     (once; see plan_screen.dom.test.mjs)
//     node tests/mark_sheets.dom.test.mjs
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
let JSDOM;
try { ({ JSDOM } = await import('jsdom')); } catch (e) { console.log('SKIPPED: jsdom is not installed. To run this test: cd pwa; npm install --save-dev jsdom@24'); process.exit(0); }
const here = path.dirname(fileURLToPath(import.meta.url)); const src = path.join(here, '..', 'src'); const out = path.join(here, `.tmp-mark-sheets-${process.pid}`);
process.on('exit', () => fs.rmSync(out, { recursive: true, force: true }));
fs.mkdirSync(out, { recursive: true });
const API = ['recordDecisions', 'recordObserved', 'recordORF', 'analysePhotos', 'replaceResults', 'getSavedAnalyses', 'getReviewCoverage', 'getReviewChannels', 'getCachedPlan',
  'markSheets', 'getSkillMistakes', 'openAuthedPage', 'worksheetPath', 'prepareOfflineCopy'];
const stubs = { '../App': 'export const useAuth = () => globalThis.__auth;',
  'react-router-dom': 'export const useNavigate = () => (...a) => globalThis.__navs.push(a); export const useLocation = () => globalThis.__location;',
  '../services/api': API.map((n) => `export const ${n} = (...a) => globalThis.__api.${n}(...a);`).join('\n') };
const entry = path.join(out, 'entry.js');
fs.writeFileSync(entry, [`export { default as Review } from ${JSON.stringify(path.join(src, 'screens/ReviewScreen.jsx'))};`,
  `export { appStore } from ${JSON.stringify(path.join(src, 'offline/store.js'))};`,
  `export { sendReviewRecords, reviewWaitingCount } from ${JSON.stringify(path.join(src, 'offline/reviewQueue.js'))};`].join('\n'));
await build({ entryPoints: { all: entry }, bundle: true, format: 'esm', platform: 'node', outdir: out, outExtension: { '.js': '.mjs' }, loader: { '.js': 'jsx', '.jsx': 'jsx' },
  external: ['react', 'react-dom', 'react-dom/client'], logLevel: 'error',
  plugins: [{ name: 'stubs', setup(b) { b.onResolve({ filter: /^(\.\.\/App|react-router-dom|\.\.\/services\/api)$/ }, (a) => ({ path: a.path, namespace: 'stub' })); b.onLoad({ filter: /.*/, namespace: 'stub' }, (a) => ({ contents: stubs[a.path], loader: 'js' })); } }] });
const dom = new JSDOM('<!doctype html><div id="root"></div>', { url: 'http://localhost/', pretendToBeVisual: true });
for (const k of ['window', 'document', 'navigator', 'HTMLElement', 'HTMLInputElement', 'HTMLSelectElement', 'Element', 'Node', 'MouseEvent', 'Event', 'CustomEvent', 'localStorage', 'sessionStorage']) Object.defineProperty(globalThis, k, { value: dom.window[k], configurable: true, writable: true });
globalThis.IS_REACT_ACT_ENVIRONMENT = true; globalThis.requestAnimationFrame = (f) => setTimeout(f, 0);
dom.window.Element.prototype.scrollIntoView = () => {};
const React = (await import('react')).default; const { act } = await import('react'); const { createRoot } = await import('react-dom/client');
const M = await import(pathToFileURL(path.join(out, 'all.mjs')).href);

// ── the fake server: the Progressors are checked by worksheet ──
const d0 = new Date(); const TODAY = `${d0.getFullYear()}-${String(d0.getMonth() + 1).padStart(2, '0')}-${String(d0.getDate()).padStart(2, '0')}`;
const sheetOf = (extra = {}) => ({ required_count: 3, ...extra, problems: [
  { number: 1, problem_hi: '47 + 28 = ___', answer: '75' }, { number: 2, problem_hi: '36 + 49 = ___', answer: '85', diagnostic_for_misconception: 'N2.3.2-M2' },
  { number: 3, problem_hi: '58 + 25 = ___', answer: '83' }, { number: 4, problem_hi: '65 + 18 = ___', answer: '83' }] });
const teach = (g) => ({ type: 'teach', teach_group: g, duration_minutes: 20, script_hi: `${g} का काम`, talking_points: { you_do_hi: 'तुम करो' } });
let worksheet = sheetOf();
const plan = () => ({ plan_date: TODAY, domain_id: 'numeracy', selected_competency_id: 'N2.3.2', served_from: 'ai',
  groups: [{ label: 'beginner', count: 0, target_competency_id: 'N2.3.1' }, { label: 'progressor', count: 4, target_competency_id: 'N2.3.2', target_competency_name_hi: 'जोड़' }, { label: 'proficient', count: 0, target_competency_id: 'N3.3.1' }],
  plan: { worksheets: { progressor: worksheet }, anchor: {}, rotation_schedule: { blocks: [teach('progressor')] } }, decisions: {}, first_judgments: {}, final_decisions: {}, today_evidence: {} });
const CH = { has_plan: true, channels: { photo: ['progressor'] }, levels: [{ channel: 'photo', level: 'progressor', competency_id: 'N2.3.2', name_hi: 'जोड़', rolls: [2, 3, 4, 5, 6] }] };
const COV = () => ({ group_rolls: [2, 3, 4, 5, 6], analysed_rolls: [], pending_rolls: [2, 3, 4, 5, 6], labels: {}, recorded: {}, sample: { mode: 'all', size: 5, group_size: 5, rolls: [2, 3, 4, 5, 6], done: [], left: [2, 3, 4, 5, 6], margin_points: 0, absent: [] } });
const MISTAKES = [{ id: 'N2.3.2-M1', name_hi: 'हासिल जोड़ना भूले', name_en: 'Forgot to carry' }, { id: 'N2.3.2-M2', name_hi: 'इकाई-दहाई उल्टे', name_en: 'Swapped ones and tens' }];
const netError = () => { const e = new Error('इंटरनेट नहीं है'); e.name = 'NetworkError'; e.offline = true; return e; };
let down = false; const sent = []; let replyBase = null;
globalThis.__navs = []; globalThis.__location = { pathname: '/review', state: { from: 'plan', channel: 'photo', level: 'progressor' } };
globalThis.__auth = { teacher: { teacher_id: 'T1' }, selectedDomain: 'numeracy', names: { 3: 'Asha' }, currentPlan: null, setSelectedDomain() {}, setCurrentPlan(p) { globalThis.__auth.currentPlan = p; } };
globalThis.__api = {
  getCachedPlan: async () => JSON.parse(JSON.stringify(plan())), getReviewChannels: async () => JSON.parse(JSON.stringify(CH)), getReviewCoverage: async () => COV(), getSavedAnalyses: async () => [],
  getSkillMistakes: async () => ({ competency_id: 'N2.3.2', mistakes: MISTAKES }),
  markSheets: async (body) => {
    if (down) throw netError();
    sent.push(body);
    const c = body.children[0]; const right = c.problems.filter((p) => p.number <= 3 && p.result === 'right').length;
    return { children_analysed: 1, children_scored: 1, per_child: [{ roll_number: c.roll_number, accuracy: right / 3, status: right === 3 ? 'achieved' : 'partially_achieved', misconceptions: [], assessed_problems: 3, extras_attempted: c.problems.filter((p) => p.number > 3 && p.result !== 'blank').length, extras_correct: c.problems.filter((p) => p.number > 3 && p.result === 'right').length, copy_errors: c.problems.filter((p) => p.mistake === 'copied').map((p) => ({ problem: p.number, by: 'teacher' })), needs_check: [] }],
             misconceptions_detected: [], skipped_duplicates: [], misconception_names: {}, today_group: {}, group_accuracy: right / 3 };
  },
  recordDecisions: async () => ({}), recordObserved: async () => ({}), recordORF: async () => ({}), analysePhotos: async () => ({}), replaceResults: async () => ({}),
  openAuthedPage: async () => {}, worksheetPath: () => '/w', prepareOfflineCopy: () => {},
};
let root;
const flush = async () => { for (let i = 0; i < 6; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); }); };
const q = (sel) => document.querySelector(sel);
const click = async (el) => { await act(async () => { el.dispatchEvent(new dom.window.MouseEvent('click', { bubbles: true })); }); await flush(); };
const choose = async (el, value) => { await act(async () => { Object.getOwnPropertyDescriptor(dom.window.HTMLSelectElement.prototype, 'value').set.call(el, value); el.dispatchEvent(new dom.window.Event('change', { bubbles: true })); }); await flush(); };
const mount = async () => { if (root) await act(async () => root.unmount()); sessionStorage.clear(); document.body.innerHTML = '<div id="root"></div>'; root = createRoot(document.getElementById('root')); await act(async () => { root.render(React.createElement(M.Review)); }); await flush(); };
let n = 0; const check = (label, ok, extra = '') => { n += 1; console.log(`  ${ok ? 'OK  ' : 'FAIL'} ${label}${ok ? '' : '  ' + extra}`); if (!ok) process.exitCode = 1; };
const mk = (roll, num, v) => q(`[data-testid="mk-${roll}-${num}-${v}"]`);

console.log('the photo is the default; marking yourself is the option');
await (await M.appStore()).clear('outbox');
await mount();
check('the photo way is on: the camera area is shown and "By photo" is pressed', !!q('.capture-area') && q('[data-testid="way-photo"]').getAttribute('aria-pressed') === 'true' && !q('[data-testid="mark-sheets"]'));
check('the option "I\'ll mark them myself" is offered', !!q('[data-testid="way-mark"]') && /मैं खुद जाँचूँगी/.test(q('[data-testid="way-mark"]').textContent));
await click(q('[data-testid="way-mark"]'));
check('choosing it replaces the camera area with the children to mark (rolls 2-5), nothing sent', !q('.capture-area') && !!q('[data-testid="mark-sheets"]') && ['2', '3', '4', '5'].every((r) => !!q(`[data-testid="mark-child-${r}"]`)) && sent.length === 0);
check('...a child\'s name is shown on her own screen (roll 3 Asha)', /Asha/.test(q('[data-testid="mark-child-3"]').textContent));
await click(q('[data-testid="way-photo"]'));
check('choosing the photo again brings the camera back', !!q('.capture-area') && !q('[data-testid="mark-sheets"]'));

console.log('\nmarking a child');
await click(q('[data-testid="way-mark"]'));
await click(q('[data-testid="mark-child-3"]'));
check('the child\'s sheet opens: a row per problem with the answer key beside it (her screen only)', !!q('[data-testid="mark-card-3"]') && q('[data-testid="mark-key-1"]').textContent === '75' && q('[data-testid="mark-key-4"]').textContent === '83');
check('...the extra problem says so, and saving is off until every core problem is marked', /अतिरिक्त/.test(q('[data-testid="mark-row-3-4"]').textContent) && q('[data-testid="mark-save-3"]').disabled && !!q('[data-testid="mark-incomplete"]'));
await click(mk(3, 1, 'right')); await click(mk(3, 2, 'wrong'));
check('a wrong answer asks "what was the mistake?" with the skill\'s own list', !!q('[data-testid="mk-why-3-2"]') && [...q('[data-testid="mk-why-3-2"]').options].some((o) => o.value === 'N2.3.2-M1') && !q('[data-testid="mk-why-3-1"]'));
const opts = [...q('[data-testid="mk-why-3-2"]').options].map((o) => o.value);
check('...the generic ones too: a careless slip (empty), the child copied the question wrongly (and the option says it is not counted in the score)', opts[0] === '' && opts[1] === 'copied' && /नहीं गिना जाएगा/.test([...q('[data-testid="mk-why-3-2"]').options][1].textContent), JSON.stringify(opts));
check('...and this problem\'s own mistake comes first in the skill\'s list, starred', opts[2] === 'N2.3.2-M2' && /★/.test([...q('[data-testid="mk-why-3-2"]').options][2].textContent), JSON.stringify(opts));
await choose(q('[data-testid="mk-why-3-2"]'), 'N2.3.2-M1');
await click(mk(3, 3, 'wrong')); await choose(q('[data-testid="mk-why-3-3"]'), 'copied');
check('still not complete? all three core problems are marked: saving is on', !q('[data-testid="mark-save-3"]').disabled);
await click(mk(3, 4, 'blank'));
await click(q('[data-testid="mark-save-3"]'));
const b = sent[0];
check('what is sent: the child, her skill and group, and each problem with its result', sent.length === 1 && b.competency_id === 'N2.3.2' && b.worksheet_level === 'progressor' && b.domain_id === 'numeracy' && b.children[0].roll_number === 3
  && JSON.stringify(b.children[0].problems.map((p) => [p.number, p.result])) === '[[1,"right"],[2,"wrong"],[3,"wrong"],[4,"blank"]]', JSON.stringify(b));
check('...the mistake picked is sent with the wrong answer (M1); "copied" is sent as copied; no mistake with a right or blank one', b.children[0].problems[1].mistake === 'N2.3.2-M1' && b.children[0].problems[2].mistake === 'copied'
  && b.children[0].problems[0].mistake === undefined && b.children[0].problems[3].mistake === undefined, JSON.stringify(b.children[0].problems));
check('after the save the child shows a result line (the server\'s level), and her card closes', !q('[data-testid="mark-card-3"]') && /33%/.test((q('[data-testid="mark-saved-3"]') || { textContent: '' }).textContent) && /आंशिक/.test(q('[data-testid="mark-saved-3"]').textContent), (q('[data-testid="mark-saved-3"]') || { textContent: 'none' }).textContent);
check('a problem marked "copied wrongly" is SAID to be left out of the score (a child with one such problem showed 100% with a wrong answer marked, unexplained)', /गिना नहीं गया/.test(q('[data-testid="mark-saved-3"]').textContent)  , q('[data-testid="mark-saved-3"]').textContent);
check('...and the screen is not taken over (the group list stays)', !!q('[data-testid="mark-child-4"]'));

console.log('\nall right, in one tap; a slip has no mistake');
await click(q('[data-testid="mark-child-4"]'));
await click(q('[data-testid="mark-all-right-4"]'));
check('"All core problems right" marks the three core problems (not the extra) and allows saving', mk(4, 1, 'right').getAttribute('aria-pressed') === 'true' && mk(4, 3, 'right').getAttribute('aria-pressed') === 'true' && mk(4, 4, 'right').getAttribute('aria-pressed') === 'false' && !q('[data-testid="mark-save-4"]').disabled);
await click(q('[data-testid="mark-save-4"]'));
check('sent as three right answers; the extra is left out', sent.length === 2 && JSON.stringify(sent[1].children[0].problems.map((p) => p.number)) === '[1,2,3]' && sent[1].children[0].problems.every((p) => p.result === 'right'));
await click(q('[data-testid="mark-child-5"]'));
await click(mk(5, 1, 'right')); await click(mk(5, 2, 'right')); await click(mk(5, 3, 'wrong'));
await click(q('[data-testid="mark-save-5"]'));
check('no extra tried: the saved line shows the core score only', !/अतिरिक्त/.test(q('[data-testid="mark-saved-4"]').textContent) && /मुख्य सवाल/.test(q('[data-testid="mark-saved-4"]').textContent), q('[data-testid="mark-saved-4"]').textContent);
await click(q('[data-testid="mark-child-6"]'));
await click(mk(6, 1, 'right')); await click(mk(6, 2, 'wrong')); await click(mk(6, 3, 'blank')); await click(mk(6, 4, 'right'));
await click(q('[data-testid="mark-save-6"]'));
check('core only: 1 of 3 core with an extra right shows the CORE score (33%) and the extra beside it, "not in the score"', /33%/.test(q('[data-testid="mark-saved-6"]').textContent) && /अतिरिक्त सवाल \(स्कोर में नहीं\): 1 में से 1 सही/.test(q('[data-testid="mark-saved-6"]').textContent), q('[data-testid="mark-saved-6"]').textContent);
check('a wrong answer with no mistake chosen is a careless slip: sent with no mistake', sent[2].children[0].problems[2].result === 'wrong' && sent[2].children[0].problems[2].mistake === undefined);

console.log('\nwith no connection');
down = true; await M.sendReviewRecords('T1');
await click(q('[data-testid="mark-child-2"]'));
await click(q('[data-testid="mark-all-right-2"]')); await click(q('[data-testid="mark-save-2"]'));
check('the sheet is kept on the phone, and the line says so; nothing is lost', /फ़ोन पर सहेजा गया/.test(q('[data-testid="mark-saved-2"]').textContent) && (await M.reviewWaitingCount('T1')) === 1 && sent.length === 4, (q('[data-testid="mark-saved-2"]') || { textContent: 'none' }).textContent);
check('...and the notice on the Review counts it', !!q('[data-testid="review-pending"]'));
down = false; const r = await M.sendReviewRecords('T1'); await flush();
check('when the connection is back it is sent once, as that child\'s marks, and the phone is empty again', r.length === 1 && r[0].status === 'sent' && sent.length === 5 && sent[4].children[0].roll_number === 2 && (await M.reviewWaitingCount('T1')) === 0, JSON.stringify(r.map((x) => x.status)));

console.log('\nsheets that are not marked problem by problem');
worksheet = sheetOf({ sheet_kind: 'writing' }); globalThis.__auth.currentPlan = null; await mount();
check('a writing sheet: the option is not offered, the photo way only', !q('[data-testid="way-mark"]') && !!q('.capture-area'));
worksheet = sheetOf({ practice: true }); globalThis.__auth.currentPlan = null; await mount();
check('a practice sheet: no option either', !q('[data-testid="way-mark"]'));
worksheet = sheetOf(); worksheet.problems[0].answer = 'CHECKLIST'; globalThis.__auth.currentPlan = null; await mount();
check('a sheet with a checklist task: no option', !q('[data-testid="way-mark"]'));
console.log(`\n${n} checks`);
if (process.exitCode) console.log('FAILED'); else console.log('OK: the photo stays the default; the teacher can mark each problem herself, pick the mistake from the skill\'s list, and with no connection it waits on the phone.');
