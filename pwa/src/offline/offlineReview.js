/**
 * The Review with no connection (handover item 11): the teacher's decisions, her observation marks (A / PA / NA) and her reading-aloud scores are saved on the
 * phone and sent when the connection is back. Photos are NOT queued (they go to the AI and need the internet).
 *
 * The same shape as the plans made offline (offlinePlans.js): records wait in the 'outbox' store, are sent oldest first, and are removed when the server has
 * them. Every one of these records is safe to send twice, because the server replaces the day's entry (a decision is overwritten, an observed mark replaces
 * that child's mark for the day, a reading score replaces that child's score for the skill and day), so a reply lost on a weak connection never double-counts.
 * Records hold roll numbers, group names and marks, never a child's name.
 *
 * Also here: a snapshot of what the Review screen reads from the server (which group is checked how, who is done today), kept in the 'meta' store (which is
 * removed whenever the signed-in person changes), so the screen opens with no connection, with the records still waiting laid over it.
 *
 * Plain functions with the store and the API passed in: the tests use the memory store and a fake API.
 */

export const REVIEW_PREFIX = 'review|';
export const KINDS = ['decisions', 'observed', 'orf', 'marks'];

export const isNetworkError = (e) => !!e && (e.offline === true || e.name === 'NetworkError');

/** One record per thing that is replaced by a later save of the same thing (so the queue never holds two versions of one decision or mark). */
export function recordKey(kind, { date, domain, stage, competency, roll } = {}) {
  if (kind === 'decisions') return `${REVIEW_PREFIX}decisions|${date}|${domain}|${stage === 'final' ? 'final' : 'first'}`;
  if (kind === 'observed') return `${REVIEW_PREFIX}observed|${date}`;
  if (kind === 'orf') return `${REVIEW_PREFIX}orf|${date}|${competency || ''}|${roll}`;
  if (kind === 'marks') return `${REVIEW_PREFIX}marks|${date}|${domain}|${competency || ''}|${roll}`;       // one child's marked sheet: marking her again replaces it
  throw new Error(`unknown review record: ${kind}`);
}

const isReview = (r) => !!r && r.review === true;
const mine = (r, teacherId) => !teacherId || !r.teacher_id || r.teacher_id === teacherId;

/** Records waiting to be sent (not the ones the server refused), oldest first. */
export async function pendingRecords(store, teacherId = null) {
  return (await store.all('outbox')).filter((r) => isReview(r) && !r.refused && mine(r, teacherId))
    .sort((a, b) => String(a.saved_at).localeCompare(String(b.saved_at)) || String(a.key).localeCompare(String(b.key)));
}

/** Records the server could not take (kept on the phone, never sent again). */
export async function refusedRecords(store, teacherId = null) {
  return (await store.all('outbox')).filter((r) => isReview(r) && r.refused && mine(r, teacherId));
}

/**
 * Keep a record on the phone. A second save of the same thing replaces / merges the first: decisions merge group by group (the later wins), observed marks
 * merge child by child, a reading score replaces the earlier one. Returns the stored record.
 */
export async function queueRecord(store, { kind, teacherId, date, domain = null, stage = 'first', payload, now = () => new Date().toISOString() }) {
  const roll = kind === 'orf' ? payload.roll_number : (kind === 'marks' ? payload.children[0].roll_number : undefined);
  const competency = (kind === 'orf' || kind === 'marks') ? payload.competency_id : undefined;
  const key = recordKey(kind, { date, domain, stage, competency, roll });
  const before = await store.get('outbox', key);
  let body = payload;
  if (before && isReview(before) && !before.refused) {
    if (kind === 'decisions') body = { decisions: { ...(before.payload.decisions || {}), ...(payload.decisions || {}) } };
    else if (kind === 'observed') {
      const same = (a, b) => a.roll_number === b.roll_number && a.competency_id === b.competency_id;
      body = { items: [...(before.payload.items || []).filter((o) => !(payload.items || []).some((n) => same(o, n))), ...(payload.items || [])] };
    }
  }
  const record = { review: true, key, kind, teacher_id: teacherId, date, domain_id: domain, stage: kind === 'decisions' ? stage : undefined,
                   payload: body, saved_at: now() };
  await store.set('outbox', key, record);
  return record;
}

/** Send one record with the API (api: { recordDecisions, recordObserved, recordORF }). Throws what the API throws. */
export function sendOne(record, teacherId, api) {
  const p = record.payload;
  if (record.kind === 'decisions') return api.recordDecisions(teacherId, record.date, record.domain_id, p.decisions, record.stage || 'first');
  if (record.kind === 'observed') return api.recordObserved(teacherId, record.date, p.items);
  if (record.kind === 'orf') return api.recordORF(teacherId, { ...p, session_date: record.date });
  if (record.kind === 'marks') return api.markSheets({ ...p, teacher_id: teacherId, session_date: record.date, domain_id: record.domain_id });
  throw new Error(`unknown review record: ${record.kind}`);
}

/**
 * Send what is waiting, oldest first. Each result: { record, status, result }.
 *   'sent'     the server has it: removed from the phone (result is the server's answer; for observed marks result.not_found lists rolls not in the class)
 *   'refused'  the server could not take it (a 4xx other than a sign-in problem): kept on the phone, never sent again
 *   'waiting'  no connection, a server error, or the session ended: tried again later; the rest wait too (so the order is kept)
 */
export async function sendRecords({ teacherId, api, store }) {
  const out = [];
  for (const record of await pendingRecords(store, teacherId)) {
    try {
      const result = await sendOne(record, teacherId, api);
      await store.del('outbox', record.key);
      out.push({ record, status: 'sent', result });
    } catch (e) {
      if (e && e.status >= 400 && e.status < 500 && e.status !== 401 && e.status !== 403) {
        await store.set('outbox', record.key, { ...record, refused: true });
        out.push({ record, status: 'refused' });
      } else {
        out.push({ record, status: 'waiting' });
        break;
      }
    }
  }
  return out;
}

/**
 * Save a record: sent now when the phone is online and nothing older is waiting, otherwise kept on the phone. Returns { status: 'sent', result } or
 * { status: 'queued', record }. A refusal by the server (a 4xx, a 5xx) is thrown as it is, so the screen says what it said before this existed;
 * only "no connection" is turned into a record on the phone. Older records are sent first: a later save never reaches the server before an earlier one.
 */
export async function submitRecord({ kind, teacherId, date, domain = null, stage = 'first', payload, api, store, online = () => true, now }) {
  const queue = () => queueRecord(store, { kind, teacherId, date, domain, stage, payload, now }).then((record) => ({ status: 'queued', record }));
  if (!online()) return queue();
  let flushed = [];
  try {
    flushed = await sendRecords({ teacherId, api, store });
  } catch { /* the store failed: fall through to a direct send */ }
  if ((await pendingRecords(store, teacherId)).length) return { ...(await queue()), flushed };         // something older could not be sent: this one waits behind it
  try {
    const result = await sendOne({ kind, date, domain_id: domain, stage, payload }, teacherId, api);
    return { status: 'sent', result, flushed };
  } catch (e) {
    if (isNetworkError(e)) return { ...(await queue()), flushed };
    throw e;
  }
}

/** The signed-in teacher is someone else: the earlier teacher's waiting records (her class's marks) are removed. */
export async function dropOthersReview(store, teacherId) {
  for (const r of await store.all('outbox')) if (isReview(r) && r.teacher_id && r.teacher_id !== teacherId) await store.del('outbox', r.key);
}

// ── what the Review screen reads, kept for use with no connection ────────────────────────────────────────────────────────────────────────────────

export const snapKey = (date, ...parts) => `${REVIEW_PREFIX}snap|${date}|${parts.map((p) => p == null ? '' : p).join('|')}`;

/** Keep a reading of the server (today's), and forget the earlier days' readings. */
export async function rememberSnapshot(store, key, value, date, now = () => new Date().toISOString()) {
  await store.set('meta', key, { saved_at: now(), value });
  for (const k of await store.keys('meta')) {
    const m = typeof k === 'string' && k.startsWith(`${REVIEW_PREFIX}snap|`) ? k.split('|')[2] : null;
    if (m && m !== date) await store.del('meta', k);
  }
}

export async function recallSnapshot(store, key) {
  const s = await store.get('meta', key);
  return s && s.value !== undefined ? s : null;
}

/**
 * fetch(): the server's reading. Returns { value, stale: false } and keeps it; when the server cannot be reached (or says nothing), the kept reading of
 * today { value, stale: true }; null when there is none. A real failure with nothing kept is thrown.
 */
export async function withSnapshot({ store, key, date, fetch }) {
  try {
    const value = await fetch();
    if (value != null) {
      try { await rememberSnapshot(store, key, value, date); } catch { /* storage full: the reading is still used */ }
      return { value, stale: false };
    }
  } catch (e) {
    const kept = await recallSnapshot(store, key);
    if (kept) return { value: kept.value, stale: true };
    throw e;
  }
  const kept = await recallSnapshot(store, key);
  return kept ? { value: kept.value, stale: true } : null;
}

/**
 * Lay the records still waiting on a group's "who is done today" reading, so a child marked a minute ago with no connection counts as done and shows her
 * mark. Only this skill's records, and only this group's children. Returns a new reading; the original is not changed.
 */
export function overlayCoverage(cov, records, { competencyId = null } = {}) {
  if (!cov || !Array.isArray(cov.group_rolls)) return cov;
  const inGroup = new Set(cov.group_rolls.map(Number));
  const marks = new Map();
  for (const r of records || []) {
    if (r.kind === 'observed') for (const i of (r.payload && r.payload.items) || []) {
      if ((!competencyId || i.competency_id === competencyId) && inGroup.has(Number(i.roll_number))) marks.set(Number(i.roll_number), { status: i.status, queued: true });
    }
    if (r.kind === 'marks') {          // a sheet marked on the phone: the child is done (her level is the server's to work out once it is sent)
      const p = r.payload || {};
      if ((!competencyId || p.competency_id === competencyId) && (p.children || []).length) {
        for (const ch of p.children) if (inGroup.has(Number(ch.roll_number))) marks.set(Number(ch.roll_number), { status: null, marked_sheet: true, queued: true });
      }
    }
    if (r.kind === 'orf') {
      const p = r.payload || {};
      if ((!competencyId || p.competency_id === competencyId) && inGroup.has(Number(p.roll_number))) {
        marks.set(Number(p.roll_number), { status: null, cwpm: p.cwpm, errors: p.error_count, queued: true });
      }
    }
  }
  if (!marks.size) return cov;
  const done = new Set(marks.keys());
  const out = { ...cov };
  out.analysed_rolls = [...new Set([...(cov.analysed_rolls || []).map(Number), ...done])].sort((a, b) => a - b);
  if (Array.isArray(cov.pending_rolls)) out.pending_rolls = cov.pending_rolls.map(Number).filter((r) => !done.has(r));
  out.recorded = { ...(cov.recorded || {}), ...Object.fromEntries([...marks].map(([r, m]) => [String(r), m])) };
  if (cov.sample && Array.isArray(cov.sample.done) && Array.isArray(cov.sample.left)) {
    const inSample = new Set((cov.sample.rolls || []).map(Number));
    const moved = [...done].filter((r) => inSample.has(r));
    out.sample = { ...cov.sample,
                   done: [...new Set([...cov.sample.done.map(Number), ...moved])].sort((a, b) => a - b),
                   left: cov.sample.left.map(Number).filter((r) => !done.has(r)) };
  }
  return out;
}
