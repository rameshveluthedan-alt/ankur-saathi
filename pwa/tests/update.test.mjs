// Keeping the app up to date (26 Nov): the logic in services/version.js and services/unsaved.js, with fakes for the service worker, the page and the clock.
//
//     node tests/update.test.mjs
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';
const here = path.dirname(fileURLToPath(import.meta.url)); const src = path.join(here, '..', 'src'); const out = path.join(here, `.tmp-update-${process.pid}`);
process.on('exit', () => fs.rmSync(out, { recursive: true, force: true }));
fs.mkdirSync(out, { recursive: true });
const entry = path.join(out, 'entry.js');
fs.writeFileSync(entry, [`export * from ${JSON.stringify(path.join(src, 'services/version.js'))};`,
  `export { setUnsaved, hasUnsaved, subscribeUnsaved, resetUnsaved } from ${JSON.stringify(path.join(src, 'services/unsaved.js'))};`,
  `export { probe, markNetworkFailed, isOnline } from ${JSON.stringify(path.join(src, 'services/network.js'))};`].join('\n'));
await build({ entryPoints: { all: entry }, bundle: true, format: 'esm', platform: 'node', outdir: out, outExtension: { '.js': '.mjs' }, external: ['react'], logLevel: 'error' });
const M = await import(pathToFileURL(path.join(out, 'all.mjs')).href);

let n = 0; const check = (label, ok, extra = '') => { n += 1; console.log(`  ${ok ? 'OK  ' : 'FAIL'} ${label}${ok ? '' : '  ' + extra}`); if (!ok) process.exitCode = 1; };
const win = () => { const seen = []; return { seen, Event: class { constructor(name) { this.type = name; } }, dispatchEvent(e) { seen.push(e.type); return true; } }; };
const res = (min) => ({ headers: { get: (k) => (k.toLowerCase() === 'x-min-client-build' && min != null ? String(min) : null) } });

console.log('too old?');
check('no limit (0 or none): never too old', !M.tooOld(0, 202611260000) && !M.tooOld(null, 202611260000) && !M.tooOld(undefined, 202611260000));
check('this build is older than the limit: too old', M.tooOld(202611261030, 202611250900));
check('this build equals or passes the limit: fine', !M.tooOld(202611261030, 202611261030) && !M.tooOld(202611261030, 202611270000));
check('an unknown build (dev server, tests: no stamp) is never counted too old', !M.tooOld(202611261030, 0) && M.BUILD === 0);
check('a limit that is not a number is ignored', !M.tooOld('abc', 202611250900));

console.log('the server names a minimum');
M.resetUpdateState(); let w = win();
check('no header: nothing happens', M.noteResponse(res(null), { build: 202611250900, win: w }) === false && M.updateState() === null && w.seen.length === 0);
check('a reply with no headers object (a fake, an opaque answer) is safe', M.noteResponse({}, { build: 202611250900, win: w }) === false && M.noteResponse(undefined, { build: 1, win: w }) === false);
check('a limit this build meets: nothing happens', M.noteResponse(res(202611250900), { build: 202611250900, win: w }) === false && M.updateState() === null);
check('a limit this build does NOT meet: "required", and the page is told', M.noteResponse(res(202611261030), { build: 202611250900, win: w }) === true && M.updateState() === 'required' && w.seen.join() === M.REQUIRED_EVENT, w.seen.join());
check('told once, not on every reply', M.noteResponse(res(202611261030), { build: 202611250900, win: w }) === false && w.seen.length === 1);

console.log('the /health probe reads the header too (it runs at opening, on the sign-in screen)');
M.resetUpdateState();
// the probe uses the real BUILD (0 here), so a stamp-less build is never blocked: the test builds nothing old
let ok = await M.probe(async () => res(202611261030));
check('a build with no stamp is not blocked by a limit (dev server, tests)', ok === true && M.updateState() === null);

console.log('the service worker: a new copy takes over');
const fakeSw = ({ controller = {} } = {}) => { const handlers = {}; const calls = { update: 0, reg: 0 };
  return { controller, calls, addEventListener: (t, f) => { handlers[t] = f; }, removeEventListener: (t) => { delete handlers[t]; }, fire: (t) => handlers[t] && handlers[t](),
    getRegistration: async () => { calls.reg += 1; return { update: async () => { calls.update += 1; } }; } }; };
const fakeDoc = () => { const h = {}; return { visibilityState: 'visible', addEventListener: (t, f) => { h[t] = f; }, removeEventListener: (t) => { delete h[t]; }, fire: (t) => h[t] && h[t]() }; };
let clock = 1000000;
M.resetUpdateState(); w = win(); let sw = fakeSw(); let doc = fakeDoc();
let watch = M.watchForUpdates({ sw, win: w, doc, now: () => clock });
await Promise.resolve(); await Promise.resolve();
check('on opening the app asks for a new copy', sw.calls.update === 1, String(sw.calls.update));
sw.fire('controllerchange');
check('a new copy took over a running one: "ready", and the page is told', M.updateState() === 'ready' && w.seen.join() === M.READY_EVENT, w.seen.join());
watch.stop();

M.resetUpdateState(); w = win(); sw = fakeSw({ controller: null }); doc = fakeDoc();
watch = M.watchForUpdates({ sw, win: w, doc, now: () => clock });
sw.fire('controllerchange');
check('the FIRST install (no copy before it) is not an update', M.updateState() === null && w.seen.length === 0);
sw.fire('controllerchange');
check('...but the next change is', M.updateState() === 'ready');
watch.stop();

M.resetUpdateState(); w = win(); sw = fakeSw(); doc = fakeDoc(); clock = 5000000;
watch = M.watchForUpdates({ sw, win: w, doc, now: () => clock });
await Promise.resolve(); await Promise.resolve();
const base = sw.calls.update;
doc.fire('visibilitychange'); await Promise.resolve(); await Promise.resolve();
check('coming back to the app within ten minutes does not ask again', sw.calls.update === base, `${sw.calls.update} vs ${base}`);
clock += 11 * 60 * 1000; doc.fire('visibilitychange'); await Promise.resolve(); await Promise.resolve();
check('...after ten minutes it does', sw.calls.update === base + 1, `${sw.calls.update} vs ${base}`);
doc.visibilityState = 'hidden'; clock += 11 * 60 * 1000; doc.fire('visibilitychange'); await Promise.resolve(); await Promise.resolve();
check('...and not while the app is hidden', sw.calls.update === base + 1);
watch.stop();
check('a browser with no service worker: nothing breaks', typeof M.watchForUpdates({ sw: null }).stop === 'function');

M.resetUpdateState(); w = win(); sw = fakeSw(); sw.getRegistration = async () => { throw new Error('offline'); };
watch = M.watchForUpdates({ sw, win: w, doc: fakeDoc(), now: () => clock });
check('a failed check (offline) is swallowed', (await watch.check(true)) === false);
watch.stop();

console.log('a "required" notice is not downgraded to "ready"');
M.resetUpdateState(); w = win(); sw = fakeSw(); doc = fakeDoc();
watch = M.watchForUpdates({ sw, win: w, doc, now: () => clock });
M.noteResponse(res(202611261030), { build: 202611250900, win: w });
sw.fire('controllerchange');
check('required stays required when a new copy arrives', M.updateState() === 'required');
watch.stop();

console.log('the refresh');
const calls = []; let reloaded = 0;
const regs = [{ unregister: async () => { calls.push('unreg1'); } }, { unregister: async () => { calls.push('unreg2'); } }];
const cacheStore = { keys: async () => ['workbox-precache-v2-https://x', 'plan-cache', 'worksheet-cache', 'competency-cache'], delete: async (k) => { calls.push(`del:${k}`); } };
await M.refreshApp({ sw: { getRegistrations: async () => regs }, cacheStore, reload: () => { reloaded += 1; } });
check('the service worker and the app\'s own saved copy are removed, then the page reloads', calls.includes('unreg1') && calls.includes('unreg2') && reloaded === 1, calls.join());
check('the saved plans and worksheets are NOT removed (only the precache)', calls.filter((c) => c.startsWith('del:')).join() === 'del:workbox-precache-v2-https://x', calls.join());
reloaded = 0;
await M.refreshApp({ sw: { getRegistrations: async () => { throw new Error('x'); } }, cacheStore: null, reload: () => { reloaded += 1; } });
check('if cleaning fails it still reloads', reloaded === 1);

console.log('what is unsaved');
M.resetUnsaved(); let tick = 0; const off = M.subscribeUnsaved(() => { tick += 1; });
check('nothing is unsaved at first', M.hasUnsaved() === false);
M.setUnsaved('review', true); M.setUnsaved('review', true);
check('a screen saying it has unsaved work is noticed (once, not twice)', M.hasUnsaved() === true && tick === 1, String(tick));
M.setUnsaved('marks', true); M.setUnsaved('review', false);
check('two screens: still unsaved while one has work', M.hasUnsaved() === true);
M.setUnsaved('marks', false);
check('all saved: nothing unsaved', M.hasUnsaved() === false && tick === 4, String(tick));
off(); M.setUnsaved('x', true); check('a listener that was removed is not called', tick === 4); M.resetUnsaved();

console.log(`\n${n} checks, ${process.exitCode ? 'FAILED' : 'all passed'}`);
