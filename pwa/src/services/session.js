/**
 * Keeping a signed-in teacher signed in (the session fix, 25 Nov). A sign-in lasts a week on the live app. Before, the week was fixed: the first request after it
 * met a 401, the app signed her out and removed her plans, and with no signal she could not sign in again. Now:
 *   - while the phone is online the session is RENEWED (POST /auth/refresh) at most twice a day, so a teacher who uses the app does not meet the end of the week;
 *   - when a session does end (nobody renewed it for a week), the app keeps the plans and the entries waiting to be sent, and asks her to sign in when she has
 *     a signal (App.jsx, components/SessionBanner.jsx); it does not remove them. A password change or reset still ends the session at once, as before;
 *   - the server stops renewing 30 days after the password was last entered (SESSION_MAX_DAYS): then she signs in again when the week is up.
 * No separate offline PIN: the phone's own lock protects the phone, and what is kept on it is roll numbers, never a name.
 *
 * renewIfDue is plain code with the API, the clock and the storage passed in; the tests use fakes.
 */
export const RENEW_EVERY_MS = 12 * 3600 * 1000;       // renewed at most twice a day
export const RETRY_AFTER_MS = 10 * 60 * 1000;          // a failed attempt is not repeated for ten minutes
const LAST_KEY = 'ankur_renewed_at';

let busy = null;
let lastTry = 0;

/**
 * Renew the session if it is due and the phone is online. api: { refreshSession }; apply(token): stores the new token without touching the plans on the phone.
 * Returns { status }: 'renewed' | 'max' (the password is due again when the week is up) | 'skipped' (offline, signed out, or renewed recently) | 'failed'
 * (no connection or a server error: tried again later) | 'ended' (the server said 401: the screens' own handling takes over). Never throws.
 */
export function renewIfDue({ api, apply, online = () => true, hasToken = () => true, now = () => Date.now(), storage = (typeof localStorage !== 'undefined' ? localStorage : null) }) {
  if (busy) return busy;
  const run = (async () => {
    try {
      if (!online() || !hasToken()) return { status: 'skipped' };
      let last = 0;
      try { last = Number(storage && storage.getItem(LAST_KEY)) || 0; } catch { /* storage unavailable */ }
      if (now() - last < RENEW_EVERY_MS) return { status: 'skipped' };
      if (now() - lastTry < RETRY_AFTER_MS) return { status: 'skipped' };
      lastTry = now();
      const res = await api.refreshSession();
      try { if (storage) storage.setItem(LAST_KEY, String(now())); } catch { /* storage unavailable */ }
      if (res && res.renewed === true && res.token) { apply(res.token); return { status: 'renewed' }; }
      return { status: 'max', reason: res && res.reason };
    } catch (e) {
      return { status: e && e.status === 401 ? 'ended' : 'failed' };
    }
  })();
  busy = run;                                                     // only while the request is really in flight (an answer given at once must not be kept)
  run.finally(() => { if (busy === run) busy = null; });
  return run;
}

/** For the tests: forget the throttle held in memory. */
export function resetSessionThrottle() { lastTry = 0; busy = null; }
