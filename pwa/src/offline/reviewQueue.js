/**
 * The Review with no connection, wired to the app (handover item 11; the logic is offline/offlineReview.js). What a screen calls:
 *   saveDecisions / saveObserved / saveOrf   save now when online, otherwise on the phone; resolve { queued, result }
 *   sendReviewRecords(teacherId)             send what is waiting (at opening, at sign-in, whenever the connection comes back; App.jsx)
 *   loadChannels / loadCoverage              the Review's readings of the server, from the phone's copy when there is no connection
 *   useReviewPending(teacherId)              how many records are waiting (for the notice on the Review screen)
 * Photos are not here: they need the internet.
 */
import { useEffect, useState } from 'react';
import * as api from '../services/api';
import { isOnline } from '../services/network';
import { appStore } from './store';
import { notify } from '../services/notify';
import { bi } from '../services/language';
import {
  submitRecord, sendRecords, pendingRecords, refusedRecords, dropOthersReview, withSnapshot, snapKey, overlayCoverage,
} from './offlineReview';

// called through the module, so a test that stubs the API with only the calls it uses still builds
const API = {
  recordDecisions: (...a) => api.recordDecisions(...a), recordObserved: (...a) => api.recordObserved(...a), recordORF: (...a) => api.recordORF(...a),
  markSheets: (...a) => api.markSheets(...a), getSkillMistakes: (...a) => api.getSkillMistakes(...a),
  getReviewChannels: (...a) => api.getReviewChannels(...a), getReviewCoverage: (...a) => api.getReviewCoverage(...a),
};

export const REVIEW_EVENT = 'ankur-review-queue';
const changed = () => { try { window.dispatchEvent(new CustomEvent(REVIEW_EVENT)); } catch { /* no window */ } };

async function save(kind, { teacherId, date, domain, stage, payload }) {
  const store = await appStore();
  const r = await submitRecord({ kind, teacherId, date, domain, stage, payload, api: API, store, online: isOnline });
  changed();
  return { queued: r.status === 'queued', result: r.result || null, record: r.record || null };
}

/** decisions: { group: 'advance' | 'reteach' | 'not_sure' }; stage 'first' or 'final'. */
export const saveDecisions = (teacherId, date, domain, decisions, stage = 'first') => save('decisions', { teacherId, date, domain, stage, payload: { decisions } });
/** items: [{ roll_number, competency_id, status }] */
export const saveObserved = (teacherId, date, items) => save('observed', { teacherId, date, payload: { items } });
/** entry: the reading score as sent to the server (session_date, roll_number, passage_id, cwpm, error_count, competency_id) */
export const saveOrf = (teacherId, entry) => save('orf', { teacherId, date: entry.session_date, payload: entry });

/** One child's worksheet marked by the teacher (item 25). body: { domain_id, competency_id, worksheet_level, children: [ONE child] }; sent now, or kept on the phone with no connection. */
export const saveMarks = (teacherId, date, body) => save('marks', { teacherId, date, domain: body.domain_id, payload: body });

let sending = null;
/** Send the records waiting on the phone while online. Tells the teacher what happened; never throws. */
export function sendReviewRecords(teacherId) {
  if (!teacherId || !isOnline()) return Promise.resolve([]);
  if (sending) return sending;
  sending = (async () => {
    try {
      const store = await appStore();
      await dropOthersReview(store, teacherId);
      const results = await sendRecords({ teacherId, api: API, store });
      const sent = results.filter((r) => r.status === 'sent');
      const refused = results.filter((r) => r.status === 'refused').length;
      const notFound = sent.flatMap((r) => (r.result && r.result.not_found) || []);
      if (sent.length) notify(bi(`बिना इंटरनेट के दर्ज की गई ${sent.length} प्रविष्टि सर्वर पर भेज दी गई।`, `${sent.length} review entr${sent.length === 1 ? 'y' : 'ies'} saved with no internet ${sent.length === 1 ? 'was' : 'were'} sent to the server.`));
      if (notFound.length) notify(bi(`रोल ${[...new Set(notFound)].join(', ')} कक्षा में नहीं हैं, इसलिए दर्ज नहीं हुए।`, `Roll ${[...new Set(notFound)].join(', ')}: not in the class, not recorded.`), 'error');
      if (refused) notify(bi('फ़ोन पर रखी एक प्रविष्टि सर्वर ने नहीं ली। वह फ़ोन पर रहेगी; उसे दोबारा दर्ज करें।', 'The server did not accept one entry kept on this phone. It stays on the phone; enter it again.'), 'error');
      if (results.length) changed();
      return results;
    } catch {
      return [];
    } finally {
      sending = null;
    }
  })();
  return sending;
}

/** How many records are waiting to be sent, for the sign-out question. */
export async function reviewWaitingCount(teacherId) {
  try { return (await pendingRecords(await appStore(), teacherId)).length; } catch { return 0; }
}

/** The records the server refused, for the notice on the Review screen. */
export async function reviewRefusedCount(teacherId) {
  try { return (await refusedRecords(await appStore(), teacherId)).length; } catch { return 0; }
}

/** The mistakes of a skill (the list she picks from when she marks a wrong answer), kept on the phone for the day. { value, stale } or null. */
export async function loadMistakes(teacherId, date, competencyId) {
  try {
    const store = await appStore();
    return await withSnapshot({ store, key: snapKey(date, teacherId, 'mistakes', competencyId), date, fetch: () => API.getSkillMistakes(competencyId) });
  } catch { return null; }
}

/** The groups' ways of checking today. { value, stale } or null. */
export async function loadChannels(teacherId, date, domain) {
  try {
    const store = await appStore();
    return await withSnapshot({ store, key: snapKey(date, teacherId, 'channels', domain), date, fetch: () => API.getReviewChannels(teacherId, date, domain) });
  } catch { return null; }
}

/** Who in a group is done today: the server's reading (or the phone's copy), with the records still waiting laid over it. { value, stale } or null. */
export async function loadCoverage(teacherId, date, domain, level, opts = {}) {
  try {
    const store = await appStore();
    const got = await withSnapshot({ store, key: snapKey(date, teacherId, 'coverage', domain, level, opts.channel), date, fetch: () => API.getReviewCoverage(teacherId, date, domain, level, opts) });
    if (!got) return null;
    const waiting = await pendingRecords(store, teacherId);
    return { ...got, value: overlayCoverage(got.value, waiting, { competencyId: opts.competencyId || null }) };
  } catch { return null; }
}

/** The number of records waiting, kept up to date while the screen is open. */
export function useReviewPending(teacherId) {
  const [n, setN] = useState(0);
  useEffect(() => {
    let alive = true;
    const read = () => reviewWaitingCount(teacherId).then((c) => { if (alive) setN(c); });
    read();
    window.addEventListener(REVIEW_EVENT, read);
    return () => { alive = false; window.removeEventListener(REVIEW_EVENT, read); };
  }, [teacherId]);
  return n;
}
