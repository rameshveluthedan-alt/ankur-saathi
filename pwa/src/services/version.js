/**
 * Keeping the app on a phone up to date (26 Nov). The service worker fetches a new copy of the app by itself, but the page already open keeps running the old one until it is
 * closed and opened again: on 26 Nov a teacher's phone refused her sign-in until she refreshed. So:
 *   - the app asks for a new copy when it opens and whenever the teacher comes back to it (watchForUpdates);
 *   - when a new copy has taken over, a notice says "a new version is ready" (components/UpdateBanner.jsx); it warns first when anything on screen is unsaved (unsaved.js);
 *   - the server can name the OLDEST build it still accepts (X-Min-Client-Build, MIN_CLIENT_BUILD): a phone older than that is asked to update (noteResponse). 0 = no limit.
 * The build stamp is the build's UTC time, YYYYMMDDHHMM, put in by vite.config.js; with no stamp (the tests, the dev server) the app never counts itself too old.
 * Plain code with the browser parts passed in, so the tests use fakes.
 */
/* global __APP_BUILD__ */
export const BUILD = (() => { try { return typeof __APP_BUILD__ !== 'undefined' ? Number(__APP_BUILD__) || 0 : 0; } catch { return 0; } })();
export const READY_EVENT = 'ankur-update-ready';
export const REQUIRED_EVENT = 'ankur-update-required';
export const CHECK_EVERY_MS = 10 * 60 * 1000;          // asking for a new copy at most every ten minutes

let state = null;       // null | 'ready' (a new version has taken over) | 'required' (this one is too old for the server)
export const updateState = () => state;
export const resetUpdateState = () => { state = null; };

/** Is this build older than the oldest the server accepts? (unknown build or no limit: never) */
export const tooOld = (min, build = BUILD) => { const m = Number(min); return build > 0 && m > 0 && build < m; };

const say = (win, name) => { try { if (win && win.dispatchEvent) win.dispatchEvent(new win.Event(name)); } catch { /* no window */ } };

/** The server's reply (any request, or the /health probe): its minimum build, if it names one. */
export function noteResponse(res, { build = BUILD, win = typeof window !== 'undefined' ? window : null } = {}) {
  let v = null;
  try { v = res && res.headers && res.headers.get ? res.headers.get('X-Min-Client-Build') : null; } catch { v = null; }
  if (v && tooOld(v, build) && state !== 'required') { state = 'required'; say(win, REQUIRED_EVENT); return true; }
  return false;
}

/**
 * Ask for a new copy of the app now and then, and notice when one takes over. Returns { check, stop }.
 * sw: navigator.serviceWorker; doc: document (for 'visibilitychange'); now: the clock.
 */
export function watchForUpdates({ sw = typeof navigator !== 'undefined' ? navigator.serviceWorker : null, win = typeof window !== 'undefined' ? window : null,
  doc = typeof document !== 'undefined' ? document : null, now = () => Date.now() } = {}) {
  if (!sw) return { check: async () => false, stop: () => {} };
  let hadController = !!sw.controller;            // the first install also "changes the controller": only a CHANGE from an earlier copy is an update
  let last = 0;
  const onChange = () => {
    if (hadController && state !== 'required') { state = 'ready'; say(win, READY_EVENT); }
    hadController = true;
  };
  sw.addEventListener('controllerchange', onChange);
  const check = async (force = false) => {
    if (!force && now() - last < CHECK_EVERY_MS) return false;
    last = now();
    try { const reg = await sw.getRegistration(); if (reg) { await reg.update(); return true; } } catch { /* offline, or no service worker: try again later */ }
    return false;
  };
  const onVisible = () => { if (doc && doc.visibilityState === 'visible') check(); };
  if (doc && doc.addEventListener) doc.addEventListener('visibilitychange', onVisible);
  check(true);
  return { check, stop: () => { sw.removeEventListener('controllerchange', onChange); if (doc && doc.removeEventListener) doc.removeEventListener('visibilitychange', onVisible); } };
}

/**
 * The reliable refresh for a phone that is too old: remove the app's own saved copy (the precache) and the service worker, then reload, so the next load comes from the server.
 * The saved plans and worksheets, the entries waiting to be sent and the sign-in are NOT touched (they live in other stores).
 */
export async function refreshApp({ sw = typeof navigator !== 'undefined' ? navigator.serviceWorker : null, cacheStore = typeof caches !== 'undefined' ? caches : null,
  reload = () => window.location.reload() } = {}) {
  try {
    if (sw && sw.getRegistrations) { const regs = await sw.getRegistrations(); await Promise.all(regs.map((r) => r.unregister())); }
    if (cacheStore && cacheStore.keys) { const names = await cacheStore.keys(); await Promise.all(names.filter((n) => /precache/i.test(n)).map((n) => cacheStore.delete(n))); }
  } catch { /* reload anyway */ }
  reload();
}
