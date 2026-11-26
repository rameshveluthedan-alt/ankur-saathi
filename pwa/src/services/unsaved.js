/**
 * What is on a screen and not yet saved (26 Nov): photos chosen but not sent, marks tapped but not saved, a reading score typed but not saved, a plan being made.
 * A refresh would lose these (what IS saved, on the phone or the server, is safe), so the update notice (components/UpdateBanner.jsx) warns when anything is here.
 * A screen says so with useUnsaved('its-name', true|false); a screen that goes away says false.
 */
import { useEffect } from 'react';

const holders = new Set();
const listeners = new Set();
const notify = () => listeners.forEach((fn) => { try { fn(); } catch { /* a listener must never break a screen */ } });

export function setUnsaved(key, on) {
  const had = holders.has(key);
  if (on && !had) { holders.add(key); notify(); }
  else if (!on && had) { holders.delete(key); notify(); }
}
export const hasUnsaved = () => holders.size > 0;
export const subscribeUnsaved = (fn) => { listeners.add(fn); return () => listeners.delete(fn); };
/** For the tests: forget everything. */
export function resetUnsaved() { holders.clear(); notify(); }

export function useUnsaved(key, on) {
  const flag = !!on;
  useEffect(() => { setUnsaved(key, flag); return () => setUnsaved(key, false); }, [key, flag]);
}
