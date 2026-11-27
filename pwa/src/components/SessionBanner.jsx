import React from 'react';
import { useAuth } from '../App';
import Bi from './Bi';

/**
 * The sign-in has ended (a week with no renewal) but the plans and entries on the phone are KEPT (services/session.js). Shown at the top until she signs in again;
 * what is on the phone still works with no connection. The button opens the sign-in screen, from which she can come back here.
 */
export default function SessionBanner() {
  const { sessionExpired, setReauth } = useAuth();
  if (!sessionExpired) return null;
  return (
    <div role="status" data-testid="session-expired" style={{ background: '#FFF4D6', color: '#5A4300', fontSize: '0.75rem', padding: '6px 10px', borderBottom: '1px solid #EBD38A', display: 'flex', gap: 8, alignItems: 'center' }}>
      <span style={{ flex: 1 }}>
        <Bi hi="🔑 आपका साइन-इन समाप्त हो गया है। फ़ोन पर रखी योजनाएँ और सहेजी गई प्रविष्टियाँ सुरक्षित हैं और बिना इंटरनेट के चलती रहेंगी। इंटरनेट होने पर फिर से साइन इन करें, तब नई योजनाएँ और सहेजी प्रविष्टियाँ भेजी जाएँगी।"
            en="🔑 Your sign-in has ended. The plans and saved entries on this phone are safe and keep working with no internet. Sign in again when you have internet; new plans and the saved entries are then sent." />
      </span>
      <button type="button" className="btn btn-primary btn-small" data-testid="session-signin" onClick={() => setReauth(true)} style={{ whiteSpace: 'nowrap' }}>
        <Bi hi="साइन इन" en="Sign in" inline />
      </button>
    </div>
  );
}
