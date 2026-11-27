import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import Bi from './Bi';
import { READY_EVENT, REQUIRED_EVENT, updateState, refreshApp } from '../services/version';
import { hasUnsaved, subscribeUnsaved } from '../services/unsaved';

/**
 * A new version of the app (26 Nov, services/version.js). Two cases:
 *  - 'ready': a newer copy has taken over; a notice at the top with a Refresh button. When something on screen is unsaved (photos chosen, marks tapped, a plan being made), it
 *    says so FIRST: a refresh loses those (what is saved on the phone or the server is safe).
 *  - 'required': the server no longer accepts this old copy. With nothing unsaved the whole screen is replaced by "update now"; with unsaved work it stays a notice, so she can
 *    save first, and becomes the full screen once nothing is left to lose.
 */
export default function UpdateBanner() {
  const [state, setState] = useState(updateState());
  const [unsaved, setUnsaved] = useState(hasUnsaved());
  const [tried, setTried] = useState(false);
  useEffect(() => {
    const ready = () => setState((s) => (s === 'required' ? s : 'ready'));
    const required = () => setState('required');
    window.addEventListener(READY_EVENT, ready); window.addEventListener(REQUIRED_EVENT, required);
    const off = subscribeUnsaved(() => setUnsaved(hasUnsaved()));
    setState(updateState()); setUnsaved(hasUnsaved());
    return () => { window.removeEventListener(READY_EVENT, ready); window.removeEventListener(REQUIRED_EVENT, required); off(); };
  }, []);
  if (!state) return null;

  const warn = unsaved && (
    <span data-testid="update-unsaved">
      <Bi hi=" पहले अपना काम भेज दें या सहेज लें: चुनी हुई फ़ोटो और बिना सहेजे अंक मिट जाएँगे। फ़ोन पर सहेजी गई प्रविष्टियाँ सुरक्षित हैं।"
          en=" Send or save your work first: photos you chose and marks you have not saved will be lost. Entries already saved on the phone are safe." inline />
    </span>
  );
  const go = () => { setTried(true); refreshApp(); };

  if (state === 'required' && !unsaved) {
    return createPortal(      // on the page itself, not inside the sticky top bar, so nothing can sit above it
      <div role="alertdialog" data-testid="update-required" style={{ position: 'fixed', inset: 0, zIndex: 1000, background: '#FAFAF8', color: '#1B2A22', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 24, textAlign: 'center', gap: 12 }}>
        <div style={{ fontSize: '2rem' }}>🔄</div>
        <h2 style={{ margin: 0 }}><Bi hi="ऐप को अपडेट करना ज़रूरी है" en="The app needs to be updated" /></h2>
        <p style={{ margin: 0, maxWidth: 420 }}>
          <Bi hi="आपके फ़ोन पर ऐप का पुराना संस्करण है और अब ठीक से नहीं चलेगा। नीचे का बटन दबाएँ। आपकी योजनाएँ और सहेजी गई प्रविष्टियाँ नहीं मिटेंगी।"
              en="This phone has an old version of the app, which will no longer work properly. Tap the button below. Your plans and saved entries will not be removed." />
        </p>
        <button type="button" className="btn btn-primary" data-testid="update-now" onClick={go}><Bi hi="अभी अपडेट करें" en="Update now" inline /></button>
        {tried && <p data-testid="update-again" style={{ margin: 0, fontSize: '0.8125rem', maxWidth: 420 }}><Bi hi="अगर यह फिर दिखे, तो ऐप को पूरी तरह बंद करके दोबारा खोलें।" en="If this shows again, close the app completely and open it again." /></p>}
      </div>,
      document.body
    );
  }
  return (
    <div role="status" data-testid={state === 'required' ? 'update-required-notice' : 'update-ready'} style={{ background: '#E8F1FB', color: '#1B3A5C', fontSize: '0.75rem', padding: '6px 10px', borderBottom: '1px solid #B7CFE8', display: 'flex', gap: 8, alignItems: 'center' }}>
      <span style={{ flex: 1 }}>
        {state === 'required'
          ? <Bi hi="🔄 ऐप का पुराना संस्करण अब नहीं चलेगा। अपडेट के लिए रीफ़्रेश दबाएँ।" en="🔄 This version of the app will no longer work. Tap Refresh to update." inline />
          : <Bi hi="🔄 ऐप का नया संस्करण तैयार है। अपडेट के लिए रीफ़्रेश दबाएँ।" en="🔄 A new version of the app is ready. Tap Refresh to update." inline />}
        {warn}
      </span>
      <button type="button" className="btn btn-primary btn-small" data-testid="update-refresh" onClick={go} style={{ whiteSpace: 'nowrap' }}><Bi hi="रीफ़्रेश" en="Refresh" inline /></button>
    </div>
  );
}
