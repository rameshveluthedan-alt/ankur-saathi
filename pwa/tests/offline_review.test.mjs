// The Review with no connection (handover item 11): decisions, observation marks and reading scores are saved on the phone when there is no connection and
// sent when it is back, oldest first, safe to send twice; the screen's readings of the server are kept for use offline, with the waiting records laid over them.
// A fake server and the memory store; no browser. (The real Review screen and the sign-out question are in offline_review.dom.test.mjs.)
//
//     cd pwa
//     node tests/offline_review.test.mjs
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { build } from 'esbuild';

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.join(here, '..', 'src');
const out = path.join(here, `.tmp-offline-review-${process.pid}`);
process.on('exit', () => fs.rmSync(out, { recursive: true, force: true }));
fs.mkdirSync(out, { recursive: true });
const entry = path.join(out, 'entry.js');
fs.writeFileSync(entry, `export * from ${JSON.stringify(path.join(src, 'offline/offlineReview.js'))};
export { memoryStore } from ${JSON.stringify(path.join(src, 'offline/store.js'))};`);
await build({ entryPoints: [entry], bundle: true, format: 'esm', platform: 'node', outfile: path.join(out, 'bundle.mjs'), loader: { '.js': 'jsx' }, logLevel: 'error' });
const m = await import(pathToFileURL(path.join(out, 'bundle.mjs')).href);

let failures = 0;
const check = (label, ok, extra) => { console.log(`  ${ok ? 'OK ' : 'FAIL'} ${label}${!ok && extra !== undefined ? '  ' + JSON.stringify(extra) : ''}`); if (!ok) failures += 1; };

// a fake server: it keeps what it was sent, in the order sent, and can be told to fail
function fakeApi() {
  const calls = [];
  const api = { calls, mode: 'ok', failOn: null,
    async _do(name, args, reply) {
      if (api.mode === 'offline') { const e = new Error('offline'); e.offline = true; e.name = 'NetworkError'; throw e; }
      if (api.mode === 'server') { const e = new Error('boom'); e.status = 500; throw e; }
      if (api.mode === 'expired') { const e = new Error('expired'); e.status = 401; throw e; }
      if (api.failOn && api.failOn(name, args)) { const e = new Error('bad'); e.status = 400; throw e; }
      calls.push([name, ...args]);
      return reply;
    },
    recordDecisions: (...a) => api._do('decisions', a, { status: 'recorded' }),
    recordObserved: (...a) => api._do('observed', a, { status: 'recorded', items_recorded: a[2].length, not_found: [] }),
    recordORF: (...a) => api._do('orf', a, { status: 'recorded', roll_number: a[1].roll_number, classification: 'achieved' }),
    markSheets: (...a) => api._do('marks', a, { children_analysed: 1, per_child: [{ roll_number: a[0].children[0].roll_number, accuracy: 1, status: 'achieved' }] }),
  };
  return api;
}
let tick = 0;
const now = () => `2026-11-25T10:00:${String(tick++).padStart(2, '0')}.000Z`;
const T = 'T1', D = '2026-11-25';
const base = { teacherId: T, date: D, domain: 'numeracy', now };
const obs = (roll, status, comp = 'N2.3.2') => ({ roll_number: roll, competency_id: comp, status });
const orf = (roll, cwpm, comp = 'L2.5.1') => ({ session_date: D, roll_number: roll, passage_id: 'RP-1', cwpm, error_count: 2, competency_id: comp });

console.log('what is kept as one record');
check('a decision is one record per day, subject and stage (first / final)', m.recordKey('decisions', { date: D, domain: 'numeracy', stage: 'first' }) !== m.recordKey('decisions', { date: D, domain: 'numeracy', stage: 'final' })
  && m.recordKey('decisions', { date: D, domain: 'numeracy' }) === m.recordKey('decisions', { date: D, domain: 'numeracy', stage: 'first' }));
check('observed marks are one record per day; a reading score one per child, skill and day',
  m.recordKey('observed', { date: D }) === m.recordKey('observed', { date: D }) && m.recordKey('orf', { date: D, competency: 'L2.5.1', roll: 3 }) !== m.recordKey('orf', { date: D, competency: 'L2.5.1', roll: 4 })
  && m.recordKey('orf', { date: D, competency: 'L2.5.1', roll: 3 }) !== m.recordKey('orf', { date: D, competency: 'L2.5.2', roll: 3 }));
check('an unknown kind is refused', (() => { try { m.recordKey('photo', {}); return false; } catch { return true; } })());

console.log('\nsaving with no connection');
let store = m.memoryStore(), api = fakeApi();
let r = await m.submitRecord({ ...base, kind: 'decisions', stage: 'first', payload: { decisions: { beginner: 'reteach' } }, api, store, online: () => false });
check('offline: the record is kept on the phone and nothing is sent', r.status === 'queued' && api.calls.length === 0 && (await m.pendingRecords(store, T)).length === 1, r);
r = await m.submitRecord({ ...base, kind: 'decisions', stage: 'first', payload: { decisions: { progressor: 'advance' } }, api, store, online: () => false });
const dec = (await m.pendingRecords(store, T))[0];
check('a second save of the same stage is merged group by group (still one record)', (await m.pendingRecords(store, T)).length === 1 && dec.payload.decisions.beginner === 'reteach' && dec.payload.decisions.progressor === 'advance', dec);
await m.submitRecord({ ...base, kind: 'decisions', stage: 'first', payload: { decisions: { beginner: 'advance' } }, api, store, online: () => false });
check('...and the later choice for a group wins', (await m.pendingRecords(store, T))[0].payload.decisions.beginner === 'advance');
await m.submitRecord({ ...base, kind: 'observed', payload: { items: [obs(1, 'achieved'), obs(2, 'not_achieved')] }, api, store, online: () => false });
await m.submitRecord({ ...base, kind: 'observed', payload: { items: [obs(2, 'partially_achieved'), obs(3, 'achieved')] }, api, store, online: () => false });
const ob = (await m.pendingRecords(store, T)).find((x) => x.kind === 'observed');
check('observed marks merge child by child: a child tapped again takes the new mark',
  ob.payload.items.length === 3 && ob.payload.items.find((i) => i.roll_number === 2).status === 'partially_achieved' && ob.payload.items.find((i) => i.roll_number === 1).status === 'achieved', ob.payload.items);
await m.submitRecord({ ...base, kind: 'orf', payload: orf(5, 30), api, store, online: () => false });
await m.submitRecord({ ...base, kind: 'orf', payload: orf(5, 44), api, store, online: () => false });
const o5 = (await m.pendingRecords(store, T)).filter((x) => x.kind === 'orf');
check('a reading score entered again for the same child replaces the first', o5.length === 1 && o5[0].payload.cwpm === 44, o5);
check('the same child on another skill is a separate record', (await m.submitRecord({ ...base, kind: 'orf', payload: orf(5, 20, 'L2.5.2'), api, store, online: () => false })).status === 'queued'
  && (await m.pendingRecords(store, T)).filter((x) => x.kind === 'orf').length === 2);
check('records hold roll numbers and marks, never a name', !/"name|name_hi|"names/.test(JSON.stringify(await store.all('outbox'))));

console.log('\nsending when the connection is back (oldest first)');
let res = await m.sendRecords({ teacherId: T, api, store });
check('everything waiting is sent and removed from the phone', res.every((x) => x.status === 'sent') && res.length === 4 && (await m.pendingRecords(store, T)).length === 0 && (await store.all('outbox')).length === 0, res.map((x) => x.status));
check('the first-saved record went first', api.calls[0][0] === 'decisions' && api.calls[1][0] === 'observed', api.calls.map((c) => c[0]));
const sentOrf = api.calls.find((c) => c[0] === 'orf');
check('a reading score is sent with the day it was entered on, not the day it is sent', sentOrf[2].session_date === D && sentOrf[2].cwpm === 44, sentOrf);
check('decisions are sent with their date, subject and stage', JSON.stringify(api.calls[0].slice(1)) === JSON.stringify([T, D, 'numeracy', { beginner: 'advance', progressor: 'advance' }, 'first']), api.calls[0]);

console.log('\nwhen sending fails');
store = m.memoryStore(); api = fakeApi();
await m.queueRecord(store, { ...base, kind: 'decisions', stage: 'first', payload: { decisions: { beginner: 'advance' } } });
await m.queueRecord(store, { ...base, kind: 'observed', payload: { items: [obs(1, 'achieved')] } });
await m.queueRecord(store, { ...base, kind: 'orf', payload: orf(2, 40) });
api.mode = 'offline';
res = await m.sendRecords({ teacherId: T, api, store });
check('no connection: the first waits and the rest wait behind it (the order is kept); nothing is lost', res.length === 1 && res[0].status === 'waiting' && (await m.pendingRecords(store, T)).length === 3, res);
api.mode = 'server';
res = await m.sendRecords({ teacherId: T, api, store });
check('a server error: tried again later, nothing lost', res[0].status === 'waiting' && (await m.pendingRecords(store, T)).length === 3);
api.mode = 'expired';
res = await m.sendRecords({ teacherId: T, api, store });
check('a session that has ended (401): waits until she signs in again', res[0].status === 'waiting' && (await m.pendingRecords(store, T)).length === 3);
api.mode = 'ok'; api.failOn = (name, a) => name === 'observed';
res = await m.sendRecords({ teacherId: T, api, store });
check('a record the server refuses (a 4xx) is kept, marked, and never sent again; the others still go',
  res.map((x) => x.status).join() === 'sent,refused,sent' && (await m.pendingRecords(store, T)).length === 0 && (await m.refusedRecords(store, T)).length === 1, res.map((x) => x.status));
api.calls.length = 0;
res = await m.sendRecords({ teacherId: T, api, store });
check('...a refused record is not sent again', res.length === 0 && api.calls.length === 0);
check('a retry after a lost reply sends the same record again (the server replaces the day\'s entry, so nothing is counted twice)', await (async () => {
  const s2 = m.memoryStore(), a2 = fakeApi();
  await m.queueRecord(s2, { ...base, kind: 'orf', payload: orf(9, 50) });
  a2.mode = 'offline';
  await m.sendRecords({ teacherId: T, api: a2, store: s2 });                  // the reply was lost: the record stays
  a2.mode = 'ok';
  await m.sendRecords({ teacherId: T, api: a2, store: s2 });
  return a2.calls.length === 1 && (await s2.all('outbox')).length === 0;
})());

console.log('\nsaving while online');
store = m.memoryStore(); api = fakeApi();
r = await m.submitRecord({ ...base, kind: 'observed', payload: { items: [obs(1, 'achieved')] }, api, store, online: () => true });
check('online with nothing waiting: sent at once, nothing kept, and the server\'s answer comes back', r.status === 'sent' && r.result.items_recorded === 1 && (await store.all('outbox')).length === 0 && api.calls.length === 1, r);
api.mode = 'offline';
r = await m.submitRecord({ ...base, kind: 'observed', payload: { items: [obs(2, 'achieved')] }, api, store, online: () => true });
check('the phone thought it was online but the request found no connection: kept on the phone', r.status === 'queued' && (await m.pendingRecords(store, T)).length === 1, r);
api.mode = 'ok'; api.calls.length = 0;
await m.submitRecord({ ...base, kind: 'orf', payload: orf(7, 33), api, store, online: () => true });
check('back online: what was waiting goes FIRST, then the new one (a later save never reaches the server before an earlier one)',
  api.calls.map((c) => c[0]).join() === 'observed,orf' && (await store.all('outbox')).length === 0, api.calls.map((c) => c[0]));
api.mode = 'server';
await m.queueRecord(store, { ...base, kind: 'decisions', stage: 'first', payload: { decisions: { beginner: 'advance' } } });
r = await m.submitRecord({ ...base, kind: 'orf', payload: orf(8, 33), api, store, online: () => true });
check('an older record that cannot be sent: the new one waits behind it, in order', r.status === 'queued' && (await m.pendingRecords(store, T)).length === 2 && (await m.pendingRecords(store, T))[0].kind === 'decisions', r);
store = m.memoryStore(); api = fakeApi(); api.failOn = () => true;
let thrown = null;
try { await m.submitRecord({ ...base, kind: 'orf', payload: orf(1, 1), api, store, online: () => true }); } catch (e) { thrown = e; }
check('a refusal by the server is thrown as before (the screen shows its message), and nothing is kept', thrown && thrown.status === 400 && (await store.all('outbox')).length === 0, thrown && thrown.status);

console.log('\nanother teacher on the phone');
store = m.memoryStore(); api = fakeApi();
await m.queueRecord(store, { ...base, teacherId: 'T1', kind: 'orf', payload: orf(1, 40) });
await m.queueRecord(store, { ...base, teacherId: 'T2', kind: 'orf', payload: orf(2, 40) });
check('each teacher sees and sends only her own records', (await m.pendingRecords(store, 'T1')).length === 1 && (await m.pendingRecords(store, 'T2')).length === 1);
await m.dropOthersReview(store, 'T2');
check('when someone else signs in, the earlier teacher\'s class marks are removed', (await store.all('outbox')).length === 1 && (await m.pendingRecords(store, 'T2')).length === 1);

console.log('\nthe screen\'s readings of the server, kept for use offline');
store = m.memoryStore();
const key = m.snapKey(D, T, 'channels', 'numeracy');
let fetchMode = 'ok';
const fetcher = (value) => async () => { if (fetchMode === 'offline') { const e = new Error('offline'); e.offline = true; throw e; } return fetchMode === 'null' ? null : value; };
let g = await m.withSnapshot({ store, key, date: D, fetch: fetcher({ has_plan: true }) });
check('online: the reading is returned and kept', g.stale === false && g.value.has_plan === true && !!(await m.recallSnapshot(store, key)));
fetchMode = 'offline';
g = await m.withSnapshot({ store, key, date: D, fetch: fetcher({ has_plan: false }) });
check('offline: the kept reading is returned, marked stale', g.stale === true && g.value.has_plan === true, g);
fetchMode = 'null';
g = await m.withSnapshot({ store, key, date: D, fetch: fetcher(null) });
check('the server answering "no" (null) also falls back to the kept reading', g && g.stale === true && g.value.has_plan === true, g);
let err = null;
try { fetchMode = 'offline'; await m.withSnapshot({ store, key: m.snapKey(D, T, 'channels', 'r1_literacy'), date: D, fetch: fetcher({}) }); } catch (e) { err = e; }
check('offline with nothing kept: the failure is thrown (the screen then behaves as it always did)', !!err && err.offline === true);
fetchMode = 'ok';
await m.withSnapshot({ store, key: m.snapKey('2026-11-26', T, 'channels', 'numeracy'), date: '2026-11-26', fetch: fetcher({ has_plan: true }) });
check('a new day forgets the earlier days\' readings', !(await m.recallSnapshot(store, key)) && !!(await m.recallSnapshot(store, m.snapKey('2026-11-26', T, 'channels', 'numeracy'))));

console.log('\nwho is done today, with what is waiting laid over it');
const cov = { group_rolls: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], analysed_rolls: [1], pending_rolls: [2, 3, 4, 5, 6, 7, 8, 9, 10], recorded: { 1: { status: 'achieved' } },
              sample: { mode: 'sample', size: 4, rolls: [1, 3, 5, 7], done: [1], left: [3, 5, 7] } };
const copy = JSON.stringify(cov);
const waiting = [{ kind: 'observed', payload: { items: [obs(3, 'not_achieved'), obs(4, 'achieved'), obs(99, 'achieved'), obs(5, 'achieved', 'N9.9.9')] } }, { kind: 'orf', payload: orf(7, 40, 'N2.3.2') }];
const o = m.overlayCoverage(cov, waiting, { competencyId: 'N2.3.2' });
check('a child marked on the phone counts as done (and not as still to do)', o.analysed_rolls.join() === '1,3,4,7' && o.pending_rolls.join() === '2,5,6,8,9,10', o);
check('...and shows her mark', o.recorded[3].status === 'not_achieved' && o.recorded[4].status === 'achieved' && o.recorded[3].queued === true);
check('...a child outside the group, or marked on another skill, is ignored', !o.analysed_rolls.includes(99) && !o.analysed_rolls.includes(5));
check('...a reading score on the phone shows its two numbers', o.recorded[7].cwpm === 40 && o.recorded[7].errors === 2);
check('...the sample\'s done and left follow', o.sample.done.join() === '1,3,7' && o.sample.left.join() === '5', o.sample);
check('...the reading kept from the server is not changed', JSON.stringify(cov) === copy);
check('nothing waiting: the same reading', m.overlayCoverage(cov, [], { competencyId: 'N2.3.2' }) === cov && m.overlayCoverage(null, waiting) === null);

console.log('\nworksheets the teacher marked herself (item 25)');
store = m.memoryStore(); api = fakeApi();
const marked = (roll, result = 'right', comp = 'N2.3.2') => ({ domain_id: 'numeracy', competency_id: comp, worksheet_level: 'progressor', children: [{ roll_number: roll, problems: [{ number: 1, result }, { number: 2, result }, { number: 3, result }] }] });
await m.submitRecord({ ...base, kind: 'marks', payload: marked(3, 'wrong'), api, store, online: () => false });
await m.submitRecord({ ...base, kind: 'marks', payload: marked(3, 'right'), api, store, online: () => false });
await m.submitRecord({ ...base, kind: 'marks', payload: marked(4), api, store, online: () => false });
const mk = await m.pendingRecords(store, T);
check('one record per child: marking a child again replaces her earlier sheet', mk.length === 2 && mk.find((x) => x.payload.children[0].roll_number === 3).payload.children[0].problems[0].result === 'right', mk.map((x) => x.key));
check('the same child on another skill is a separate record', (await m.submitRecord({ ...base, kind: 'marks', payload: marked(3, 'right', 'N9.9.9'), api, store, online: () => false })).status === 'queued' && (await m.pendingRecords(store, T)).length === 3);
await store.del('outbox', (await m.pendingRecords(store, T)).find((x) => x.payload.competency_id === 'N9.9.9').key);
const covM = { group_rolls: [2, 3, 4, 5], analysed_rolls: [2], pending_rolls: [3, 4, 5], recorded: {}, sample: { rolls: [3, 4, 5], done: [], left: [3, 4, 5] } };
const oM = m.overlayCoverage(covM, await m.pendingRecords(store, T), { competencyId: 'N2.3.2' });
check('children marked on the phone count as done on the list', oM.analysed_rolls.join() === '2,3,4' && oM.pending_rolls.join() === '5' && oM.sample.done.join() === '3,4' && oM.sample.left.join() === '5', oM);
res = await m.sendRecords({ teacherId: T, api, store });
const sentMarks = api.calls.filter((c) => c[0] === 'marks').map((c) => c[1]);
check('sent when the connection is back: the child\'s marks with the teacher, the day and the subject; the phone is emptied', res.length === 2 && res.every((x) => x.status === 'sent') && sentMarks.length === 2
  && sentMarks.every((b) => b.teacher_id === T && b.session_date === D && b.domain_id === 'numeracy' && b.competency_id === 'N2.3.2') && (await store.all('outbox')).length === 0, sentMarks);
check('a refusal by the server (a 4xx) is thrown to the screen as before and nothing is kept', await (async () => {
  const a2 = fakeApi(); a2.failOn = () => true; const s2 = m.memoryStore(); let e = null;
  try { await m.submitRecord({ ...base, kind: 'marks', payload: marked(7), api: a2, store: s2, online: () => true }); } catch (x) { e = x; }
  return !!e && e.status === 400 && (await s2.all('outbox')).length === 0;
})());

if (failures) { console.log(`\nFAILED (${failures})`); process.exit(1); }
console.log('\nOK: decisions, marks and reading scores are kept on the phone with no connection, sent oldest first when it is back, never lost or doubled; the screen\'s readings are kept for offline use.');
