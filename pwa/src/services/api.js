/**
 * Ankur Saathi — API Service
 * Centralized backend calls. In dev, Vite proxies /api to localhost:8000.
 */

import { NetworkError, markNetworkFailed } from './network';
import { noteResponse } from './version';
import { clearPrivateCaches, clearOfflineStore } from './offlineCache';

const BASE = '/api';
// LAB PHONE TEST ONLY: the app was built or served with VITE_MOCK_SIGNAL=1 (see request() below). Outside Vite (the tests' own bundles) there is no import.meta.env: off.
const MOCK_SIGNAL = typeof import.meta.env !== 'undefined' && import.meta.env.VITE_MOCK_SIGNAL === '1';
const TOKEN_KEY = 'ankur_token';

const OWNER_KEY = 'ankur_owner';             // whose class the copies on this phone are (the teacher id of the last sign-in)
export const getToken = () => { try { return localStorage.getItem(TOKEN_KEY); } catch { return null; } };
const getOwner = () => { try { return localStorage.getItem(OWNER_KEY); } catch { return null; } };
/** A renewed session (POST /auth/refresh): the same teacher, a new token. Nothing on the phone is removed. */
export const renewToken = (t) => { try { if (t) localStorage.setItem(TOKEN_KEY, t); } catch { /* storage unavailable */ } };
// owner: the teacher id, given when SIGNING IN. Signing in again as the SAME teacher (after a session ended with no signal, or a password change) keeps her
// prepared plans and the entries waiting to be sent; a different teacher, or signing out, removes the copies as before.
export const setToken = (t, owner = null) => {
  const before = getToken();
  const sameTeacher = !!(t && owner && getOwner() === String(owner));
  try {
    if (t) localStorage.setItem(TOKEN_KEY, t); else localStorage.removeItem(TOKEN_KEY);
    if (t && owner) localStorage.setItem(OWNER_KEY, String(owner)); else if (!t) localStorage.removeItem(OWNER_KEY);
  } catch { /* storage unavailable */ }
  if (before !== (t || null) && !sameTeacher) { clearPrivateCaches(); clearOfflineStore(); }       // signing in or out: the offline copies of the last person's plan and worksheets go, and the plans prepared for no connection (see offlineCache.js)
};

// Every call carries the session token. A 401 means the session has ended (sign in again); a 403 "pin_change_required"
// means the school leader reset the password (or it is a first sign-in) and the teacher must choose a new one before anything else.
export async function authFetch(url, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let res;
  try { res = await fetch(url, { ...options, headers }); } catch { markNetworkFailed(); throw new NetworkError(); }      // no connection: say so plainly instead of the browser's "Failed to fetch"
  noteResponse(res);      // the server names the oldest app build it accepts (version.js)
  // (an answer does NOT clear a failure: the service worker may have answered from its saved copy; only a probe does, see network.js)
  if (res.status === 401 && token) {
    // 'expired' only means the week is up: the plans and entries on the phone are kept and she signs in again when she has a signal (App.jsx). Anything else
    // (a password changed or reset, an unknown account) ends the session as before.
    const body = await res.clone().json().catch(() => ({}));
    window.dispatchEvent(new Event(body && body.detail && body.detail.code === 'expired' ? 'ankur-session-expired' : 'ankur-auth-ended'));
  }
  if (res.status === 403) {
    const body = await res.clone().json().catch(() => ({}));
    if (body && body.detail && body.detail.code === 'pin_change_required') window.dispatchEvent(new Event('ankur-pin-change'));
  }
  return res;
}

// The server's reason, whether `detail` is a plain string or {message, code}
const detailText = (err, fallback) => {
  const d = err && err.detail;
  if (!d) return fallback;
  if (typeof d === 'string') return d;
  return d.message || fallback;
};

async function request(path, options = {}) {
  const res = await authFetch(`${BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...options.headers },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    const e = new Error(detailText(err, `API error ${res.status}`));
    e.status = res.status;
    e.code = err && err.detail && err.detail.code;
    e.detail = err && err.detail;
    throw e;
  }
  const data = await res.json();
  // LAB PHONE TEST ONLY (VITE_MOCK_SIGNAL=1): a mock signal panel on plans the server has not given one yet (services/devMockSignal.js). Off in a normal build.
  if (MOCK_SIGNAL) {
    const { isPlanPath, withMockSignal } = await import('./devMockSignal');
    if (isPlanPath(path)) return withMockSignal(data);
  }
  return data;
}

// ── Auth ──
// Employee code (six letters or digits) and password. (The field of the request is still called "pin".) Accounts are made by the school leader: there is no registration call any more.
export const login = (employeeCode, password) =>
  request('/auth/login', { method: 'POST', body: JSON.stringify({ employee_code: employeeCode, pin: password }) });

export const changePin = (currentPin, newPin) =>
  request('/auth/change-pin', { method: 'POST', body: JSON.stringify({ current_pin: currentPin, new_pin: newPin }) });

export const getMe = () => request('/auth/me');
// Renew a session that is still valid ({ renewed: true, token } or { renewed: false, reason: 'session_max' }); services/session.js decides when
export const refreshSession = () => request('/auth/refresh', { method: 'POST' });

// The school leader: accounts only, never a child's data
export const adminSchool = () => request('/admin/school');
export const adminTeachers = () => request('/admin/teachers');
// The school leader sets a class's medium of instruction ('hi' or 'en', 1 Dec): that teacher's next plans follow it
export const adminSetClassMedium = (teacherId, medium) => request(`/admin/teachers/${teacherId}/class-medium`, { method: 'POST', body: JSON.stringify({ medium }) });
export const adminResetPin = (id) => request(`/admin/teachers/${id}/reset-pin`, { method: 'POST' });
export const adminUnlock = (id) => request(`/admin/teachers/${id}/unlock`, { method: 'POST' });
export const adminRecordConsent = (version) => request('/admin/school/consent', { method: 'POST', body: JSON.stringify({ version }) });

// A plain link cannot carry the token, so printed pages and downloads are fetched with it and then opened.
export async function openAuthedPage(path) {
  const w = window.open('', '_blank');                       // opened first, so a phone's pop-up blocker allows it
  let res;
  try { res = await authFetch(`${BASE}${path}`); } catch (e) { if (w) w.close(); throw e; }       // no network: do not leave a blank tab behind
  if (!res.ok) { if (w) w.close(); const err = await res.json().catch(() => ({})); throw new Error(detailText(err, 'Could not open the page')); }
  const url = URL.createObjectURL(new Blob([await res.text()], { type: 'text/html' }));
  if (w) w.location.href = url; else window.open(url);
}
// A server page (a worksheet) as HTML text, shown INSIDE the app (screens/PageViewer.jsx): no pop-up tab, so it works the same on a desktop, on a phone
// and offline (the service worker keeps the answer). The hackathon evaluators could not open the worksheets on a desktop (12 Nov) through the pop-up tab.
export async function fetchAuthedPage(path) {
  const res = await authFetch(`${BASE}${path}`);
  if (!res.ok) { const err = await res.json().catch(() => ({})); throw new Error(detailText(err, 'Could not open the page')); }
  return res.text();
}
export async function downloadAuthed(path, filename) {
  const res = await authFetch(`${BASE}${path}`);
  if (!res.ok) { const err = await res.json().catch(() => ({})); throw new Error(detailText(err, 'Could not download the file')); }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement('a');
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}
export const worksheetPath = (teacherId, planDate, domainId, level) => `/worksheet/${teacherId}/${planDate}/${domainId}/${level}`;

// Right after a plan appears, make its offline copy, one request at a time and quietly: first the STORED plan (the address the app reopens it from after a reload: a plan just generated came
// straight from the server's reply, so that address had never been asked for), then each level's worksheet. The service worker keeps every answer (vite.config.js), so the teacher can
// reopen the plan and print the worksheets later with no network. A failure stops it silently: this only prepares a copy.
export async function prepareOfflineCopy(teacherId, planDate, domainId, levels) {
  const paths = [`/plan/${teacherId}/${planDate}/${domainId}`, ...(levels || []).map(level => worksheetPath(teacherId, planDate, domainId, level))];
  for (const p of paths) {
    try { await authFetch(`${BASE}${p}`); } catch { return; }
  }
}

// The names the teacher entered: shown on her own screens only (never sent to the AI)
export const getNames = async (teacherId) => {
  const res = await authFetch(`${BASE}/children/names/${teacherId}`);
  return res.ok ? ((await res.json()).names || {}) : {};
};
// Her own class report WITH names (the officer report has roll numbers only)
export const downloadClassReport = (teacherId) => downloadAuthed(`/progress/export/class/${teacherId}`, 'class_report.csv');
export const downloadOfficerReport = (teacherId) => downloadAuthed(`/progress/export/${teacherId}`, 'officer_report.csv');

// ── Class register (bulk enrolment) ──
// fetched and saved like the reports: a plain link to /api/... is answered by the installed app's own page, not by the server
export const downloadRegisterTemplate = () => downloadAuthed('/register/template', 'class_register_template.csv');
export const previewRegister = async (teacherId, file) => {
  const fd = new FormData();
  fd.append('teacher_id', teacherId);
  fd.append('file', file);
  const res = await authFetch(`${BASE}/register/preview`, { method: 'POST', body: fd });
  if (!res.ok) { const err = await res.json().catch(() => ({})); throw new Error(detailText(err, 'Could not read the file')); }
  return res.json();
};
export const commitRegister = async (teacherId, filename, rows) => {
  const res = await authFetch(`${BASE}/register/commit`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ teacher_id: teacherId, filename, rows }) });
  if (!res.ok) { const err = await res.json().catch(() => ({})); throw new Error(detailText(err, 'Could not enrol the children')); }
  return res.json();
};

// ── Plan ──
export const getCompetencies = (domainId) =>
  request(`/plan/competencies/${domainId}`);

export const getCurriculumWeek = (gradeLevel, domainId, weekNumber) =>
  request(`/plan/curriculum-week?grade_level=${gradeLevel}&domain_id=${domainId}&week_number=${weekNumber}`);

export const getGroups = (teacherId, domainId) =>
  request(`/plan/groups/${teacherId}/${domainId}`);

// options: { groupSkills: {beginner, proficient}, reteachGroups: [...], sessionMinutes: 45 | 60 | 90, replace: true (the teacher confirmed replacing today's plan) }. Omitted: the plan derives each group's skill from competencyId, decides about a re-teach
// itself (the old way), and uses the teacher's stored teaching time (90 unless changed).
export const generatePlan = (teacherId, competencyId, domainId, planDate, options = {}) =>
  request(`/plan/generate?teacher_id=${teacherId}`, {
    method: 'POST',
    body: JSON.stringify({
      competency_id: competencyId, domain_id: domainId, plan_date: planDate,
      ...(options.groupSkills ? { group_skills: options.groupSkills } : {}),
      ...(options.reteachGroups ? { reteach_groups: options.reteachGroups } : {}),
      ...(options.sessionMinutes ? { session_minutes: options.sessionMinutes } : {}),
      ...(options.replace ? { replace: true } : {}),       // without it the server never replaces an existing plan (HTTP 409 plan_exists)
      ...(options.source === 'library' ? { source: 'library' } : {}),       // the "⚡" quick plan: built from the block library, no AI call (HTTP 409 library_unavailable when it cannot)
    }),
  });

// Plans prepared for use with no connection (docs/drafts/OFFLINE_ASSEMBLER_PLAN.md): the phone lists its likely choices, the server builds each
// from the block library through its own pipeline, WITHOUT storing it. items: [{ key, competency_id, plan_date, group_skills, reteach_groups, session_minutes }]
export const prepareOfflinePlans = (teacherId, domainId, items) =>
  request(`/offline/prepare?teacher_id=${teacherId}`, { method: 'POST', body: JSON.stringify({ domain_id: domainId, items }) });

// A plan made on the phone with no connection, sent when it is back online: stored once per client id ({status: 'stored' | 'duplicate'});
// HTTP 409 plan_exists when another plan is already stored for that day (the server's is kept)
export const uploadOfflinePlan = (teacherId, body) =>
  request(`/plan/offline?teacher_id=${teacherId}`, { method: 'POST', body: JSON.stringify(body) });

// What each group's skill could be on planDate, from the teacher's decisions at the last review
export const getGroupProposal = (teacherId, domainId, planDate) =>
  request(`/plan/proposal/${teacherId}/${domainId}?plan_date=${planDate}`);

// The skills the plan derives for the three groups when this skill is selected
export const getLadder = (competencyId) => request(`/plan/ladder/${competencyId}`);

export const getCachedPlan = (teacherId, planDate, domainId) =>
  request(`/plan/${teacherId}/${planDate}/${domainId}`);

// ── Review ──
// stage: 'first' (the judgment before looking at the children's work, Review step 1) or 'final' (the decision after it, step 3)
export const recordDecisions = (teacherId, planDate, domainId, decisions, stage = 'first') =>
  request(`/review/decisions?teacher_id=${teacherId}`, {
    method: 'POST',
    body: JSON.stringify({ plan_date: planDate, domain_id: domainId, decisions, stage }),
  });

export const recordObserved = (teacherId, sessionDate, items) =>
  request(`/review/observed?teacher_id=${teacherId}`, {
    method: 'POST',
    body: JSON.stringify({ session_date: sessionDate, items }),
  });

export const recordORF = (teacherId, entry) =>
  request(`/review/orf?teacher_id=${teacherId}`, {
    method: 'POST',
    body: JSON.stringify(entry),
  });

// The photo analyses already done today (one per worksheet level), so a teacher can reopen one after pressing Back
export const getSavedAnalyses = async (teacherId, date, domainId) => {
  const res = await authFetch(`${BASE}/review/analyses/${teacherId}/${date}/${domainId}`);
  if (!res.ok) return [];
  return (await res.json()).analyses || [];
};

// Who in the group has been analysed today and who is still to do (so nobody is photographed twice)
// Which way of capturing evidence (photo, observed, oral reading) each group's skill needs today
export const getReviewChannels = async (teacherId, date, domainId) => {
  const res = await authFetch(`${BASE}/review/channels/${teacherId}/${date}/${domainId}`);
  return res.ok ? res.json() : null;
};

export const getReviewCoverage = async (teacherId, date, domainId, level, opts = {}) => {
  const q = new URLSearchParams();
  if (opts.absent && opts.absent.length) q.set('absent', opts.absent.join(','));   // sampled children who are away today
  if (opts.sampleSize) q.set('sample_size', opts.sampleSize);
  if (opts.channel) q.set('channel', opts.channel);                                  // photo | observed | orf
  const res = await authFetch(`${BASE}/review/coverage/${teacherId}/${date}/${domainId}/${level}${q.toString() ? '?' + q.toString() : ''}`);
  return res.ok ? res.json() : null;
};

export const analysePhotos = async (teacherId, formData) => {
  const res = await authFetch(`${BASE}/review/analyse-photos`, {
    method: 'POST',
    body: formData, // multipart — no Content-Type header (browser sets boundary)
  });
  if (!res.ok) {
    // show the server's reason (for example: no plan generated for today) instead of a generic message
    const err = await res.json().catch(() => ({}));
    const e = new Error(detailText(err, 'Photo analysis failed'));
    e.status = res.status; e.code = err && err.detail && err.detail.code; e.detail = err && err.detail;
    throw e;
  }
  return res.json();
};

// The teacher marks the worksheets herself, the optional way beside the photo (handover item 25). body: { teacher_id, session_date, domain_id, competency_id, worksheet_level,
// children: [{ roll_number, problems: [{ number, result: 'right' | 'wrong' | 'blank', mistake }] }] }; mistake: a mistake id of the skill, 'copied', or none. No photo, no AI.
export const markSheets = (body) => request('/review/mark-sheets', { method: 'POST', body: JSON.stringify(body) });
// The mistakes of a skill, in the knowledge base's order: the list she picks from when she marks a wrong answer
export const getSkillMistakes = (competencyId) => request(`/review/mistakes/${encodeURIComponent(competencyId)}`);

// "Use the new photos" for children already marked today (16 Nov): the AI's readings kept by that analysis replace their earlier results.
// No photos are sent and the AI is not called again.
export const replaceResults = (teacherId, analysisId, rolls) =>
  request('/review/replace-results', { method: 'POST', body: JSON.stringify({ teacher_id: teacherId, analysis_id: analysisId, rolls }) });

// ── Progress ──
// on: the phone's own date (services/today.js), so "today" on the Progress screen is the same day the Review saved under.
// The answer also carries today[subject].by_level (each group's counts and decision today) and numeracy_today / literacy_today on each child.
export const getProgressDashboard = (teacherId, on) =>
  request(`/progress/dashboard/${teacherId}${on ? `?on=${on}` : ''}`);

// The mentor report for an officer's visit (the last 4 weeks up to `on`, the phone's date): counts and roll numbers only, with talking points from fixed rules
export const getMentorSummary = (teacherId, on) =>
  request(`/progress/mentor/${teacherId}${on ? `?on=${on}` : ''}`);

// The teacher's class summary (the last 4 weeks up to `on`): roll numbers only, the page adds the names this phone holds
export const getClassSummary = (teacherId, on) =>
  request(`/progress/class-summary/${teacherId}${on ? `?on=${on}` : ''}`);

// ── Baseline ──
export const generateBaseline = (domainId, gradeLevels) =>
  request('/baseline/generate', {
    method: 'POST',
    body: JSON.stringify({ domain_id: domainId, grade_levels: gradeLevels }),
  });

export const submitBaseline = (teacherId, domainId, results) =>
  request(`/baseline/submit?teacher_id=${teacherId}`, {
    method: 'POST',
    body: JSON.stringify({ domain_id: domainId, results }),
  });
