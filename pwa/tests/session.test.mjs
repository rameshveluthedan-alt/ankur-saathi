// Keeping a signed-in teacher signed in (the session fix, 25 Nov): the session is renewed while the phone is online, at most twice a day, never when offline or
// signed out, never in a hurry after a failure; the server's "no more renewals" and a 401 are told apart. A fake API, clock and storage; no browser.
//
//     cd pwa
//     node tests/session.test.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.join(here, `.tmp-session-${process.pid}`);
process.on('exit', () => fs.rmSync(out, { recursive: true, force: true }));
fs.mkdirSync(out, { recursive: true });
await build({ entryPoints: [path.join(here, '..', 'src', 'services', 'session.js')], bundle: true, format: 'esm', platform: 'node', outfile: path.join(out, 'session.mjs'), logLevel: 'error' });
const m = await import(pathToFileURL(path.join(out, 'session.mjs')).href);

let failures = 0;
const check = (label, ok, extra) => { console.log(`  ${ok ? 'OK ' : 'FAIL'} ${label}${!ok && extra !== undefined ? '  ' + JSON.stringify(extra) : ''}`); if (!ok) failures += 1; };

const HOUR = 3600 * 1000;
let clock = 1_000 * HOUR;
const mem = () => { const d = new Map(); return { getItem: (k) => (d.has(k) ? d.get(k) : null), setItem: (k, v) => d.set(k, String(v)) }; };
let storage = mem();
let applied = [], calls = 0, reply = { renewed: true, token: 'NEW', expires_in_hours: 168 }, fail = null;
const api = { refreshSession: async () => { calls += 1; if (fail) throw fail; return reply; } };
const base = () => ({ api, apply: (t) => applied.push(t), online: () => true, hasToken: () => true, now: () => clock, storage });
const reset = () => { m.resetSessionThrottle(); storage = mem(); applied = []; calls = 0; reply = { renewed: true, token: 'NEW' }; fail = null; clock += 100 * HOUR; };

console.log('when it renews');
reset();
let r = await m.renewIfDue(base());
check('online, signed in, never renewed: the session is renewed and the new token is applied', r.status === 'renewed' && calls === 1 && applied.join() === 'NEW', r);
clock += 5 * HOUR; r = await m.renewIfDue(base());
check('five hours later: nothing (at most twice a day)', r.status === 'skipped' && calls === 1, r);
clock += 8 * HOUR; r = await m.renewIfDue(base());
check('thirteen hours after the last renewal: renewed again', r.status === 'renewed' && calls === 2, r);

console.log('\nwhen it does not');
reset();
check('offline: no call', (await m.renewIfDue({ ...base(), online: () => false })).status === 'skipped' && calls === 0);
check('signed out: no call', (await m.renewIfDue({ ...base(), hasToken: () => false })).status === 'skipped' && calls === 0);
reset(); fail = Object.assign(new Error('offline'), { offline: true });
r = await m.renewIfDue(base());
check('no connection when it tried: "failed", nothing applied, and the time is NOT recorded as renewed', r.status === 'failed' && applied.length === 0 && storage.getItem('ankur_renewed_at') === null, r);
r = await m.renewIfDue(base());
check('...and it is not tried again within ten minutes (no hammering a weak connection)', r.status === 'skipped' && calls === 1, r);
clock += 11 * 60 * 1000; fail = null; r = await m.renewIfDue(base());
check('...but is tried again after ten minutes, and works', r.status === 'renewed' && calls === 2, r);
reset(); fail = Object.assign(new Error('boom'), { status: 500 });
check('a server error is "failed" too, never thrown', (await m.renewIfDue(base())).status === 'failed');
reset(); fail = Object.assign(new Error('expired'), { status: 401 });
check('a 401 is "ended": the app\'s own handling (a banner, or sign-in) takes over; nothing applied', (await m.renewIfDue(base())).status === 'ended' && applied.length === 0);

console.log('\nthe server stops renewing');
reset(); reply = { renewed: false, reason: 'session_max' };
r = await m.renewIfDue(base());
check('after the 30-day limit the answer is "max": nothing applied, and it is not asked again for half a day', r.status === 'max' && r.reason === 'session_max' && applied.length === 0 && storage.getItem('ankur_renewed_at') !== null, r);
clock += 20 * 60 * 1000; r = await m.renewIfDue(base());
check('...asked again later (the next day), the password is due when the week is up', r.status === 'skipped');

console.log('\ntwo at once');
reset();
const slow = { refreshSession: () => new Promise((res) => setTimeout(() => { calls += 1; res({ renewed: true, token: 'X' }); }, 20)) };
const [a, b] = await Promise.all([m.renewIfDue({ ...base(), api: slow }), m.renewIfDue({ ...base(), api: slow })]);
check('two calls at the same moment make ONE request', calls === 1 && a.status === 'renewed' && b.status === 'renewed', calls);
check('no storage at all (a private window): still works, never throws', (await (async () => { reset(); return m.renewIfDue({ ...base(), storage: null }); })()).status === 'renewed');

if (failures) { console.log(`\nFAILED (${failures})`); process.exit(1); }
console.log('\nOK: the session is renewed while online (at most twice a day), never offline, never hammered; a 401 and the server\'s limit are told apart.');
