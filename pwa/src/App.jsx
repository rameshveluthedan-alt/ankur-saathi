import React, { useState, useEffect, useRef, createContext, useContext } from 'react';
import { BrowserRouter, Routes, Route, useNavigate, useLocation } from 'react-router-dom';
import PlanScreen from './screens/PlanScreen';
import YojanaScreen from './screens/YojanaScreen';
import PlanPrint from './screens/PlanPrint';
import TickSheet from './screens/TickSheet';
import PageViewer from './screens/PageViewer';
import ReportView from './screens/ReportView';
import MentorReport from './screens/MentorReport';
import ClassSummary from './screens/ClassSummary';
import ReviewScreen from './screens/ReviewScreen';
import ProgressScreen from './screens/ProgressScreen';
import LoginScreen from './screens/LoginScreen';
import OfflineBanner from './components/OfflineBanner';
import Notices from './components/Notices';
import LangSwitch, { useLang } from './components/LangSwitch';
import { probe, subscribe, isOnline } from './services/network';
import { TAB_RESELECT_EVENT, tabTap, TABS, activeTab } from './services/tabs';
import RegisterScreen from './screens/RegisterScreen';
import AccountScreen from './screens/AccountScreen';
import ChangePinScreen from './screens/ChangePinScreen';
import ConsentGate from './screens/ConsentGate';
import { getNames, getToken, setToken, renewToken, refreshSession, getCachedPlan } from './services/api';
import { renewIfDue } from './services/session';
import SessionBanner from './components/SessionBanner';
import UpdateBanner from './components/UpdateBanner';
import { watchForUpdates } from './services/version';
import { prepareOffline, sendOffline, clearOfflineOutbox, SENT_EVENT } from './offline/prepareNow';
import { sendReviewRecords } from './offline/reviewQueue';
import Bi from './components/Bi';

export const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

function BottomNav() {
  const location = useLocation();
  const navigate = useNavigate();
  const path = location.pathname;
  if (path === '/plan/print' || path === '/plan/ticks' || path === '/progress/mentor' || path === '/progress/class' || path === '/page') return null;        // the printed pages (plan, tick sheet, mentor report, class summary) stand alone: no bottom bar

  const tabs = TABS;
  const lit = activeTab(path);

  return (
    <nav className="bottom-nav">
      {tabs.map(t => (
        <button key={t.id} className={`nav-item ${lit === t.id ? 'active' : ''}`} data-testid={`nav-${t.id.replace('/', '') || 'plan'}`}
          onClick={() => {
            if (tabTap(path, t.id) === 'reselect') {            // the screen we are on: scroll it to the top, and tell it (the Plan screen goes back to choosing a skill)
              window.scrollTo({ top: 0, behavior: 'smooth' });
              window.dispatchEvent(new CustomEvent(TAB_RESELECT_EVENT, { detail: t.id }));
            } else navigate(t.id);
          }}>
          <span className="nav-icon">{t.icon}</span>
          <span style={{fontSize:'0.75rem'}}><Bi hi={t.hi} en={t.en} /></span>
        </button>
      ))}
    </nav>
  );
}

function AppShell() {
  const { teacher, reauth, setReauth } = useAuth();
  if (!teacher || !getToken()) return <><UpdateBanner /><OfflineBanner /><LangSwitch /><LoginScreen /></>;
  // the sign-in ended but her plans are kept (services/session.js): she chose to sign in again now; "back" returns to the phone as it was, offline use and all
  if (reauth) return (
    <>
      <UpdateBanner /><OfflineBanner /><LangSwitch />
      <div style={{ padding: '8px 16px 0' }}>
        <button type="button" className="btn btn-secondary btn-small" data-testid="session-back" onClick={() => setReauth(false)}>
          ← <Bi hi="बिना साइन इन के फ़ोन की योजनाएँ देखें" en="Back to the plans on this phone" inline />
        </button>
      </div>
      <LoginScreen />
    </>
  );
  if (teacher.must_change_pin) return <><UpdateBanner /><LangSwitch /><ChangePinScreen forced /></>;       // a first sign-in or a reset by the school leader: choose a new password first
  if (teacher.consent_needed) return <><UpdateBanner /><LangSwitch /><ConsentGate /></>;                   // the school leader confirms the consent statement, once, before anything else
  // no हिं / EN pill on the app's own screens (1 Dec): above a lesson it looked like "translate this plan". The app language is on Profile;
  // the plan's language is the class's medium. The sign-in screens above keep the pill, so anyone can read them.
  return (
    <>
      <div style={{ position: 'sticky', top: 0, zIndex: 30 }}>
        <UpdateBanner />
        <OfflineBanner />
        <SessionBanner />
        {teacher.is_demo && (
          <div data-testid="demo-banner" style={{ background: 'var(--info-bg)', color: 'var(--info)', fontSize: '0.7rem', padding: '4px 96px 4px 10px', minHeight: 32, display: 'flex', alignItems: 'center' }}>
            <span><Bi hi="डेमो अकाउंट: सिर्फ़ काल्पनिक डेटा, असली बच्चों के नाम न डालें।" en="Demo account: fictional data only. Do not enter real children's names." inline /></span>
          </div>
        )}
      </div>
      <Routes>
        <Route path="/" element={<PlanScreen />} />
        <Route path="/yojana" element={<YojanaScreen />} />
        <Route path="/plan/print" element={<PlanPrint />} />
        <Route path="/plan/ticks" element={<TickSheet />} />
        <Route path="/page" element={<PageViewer />} />
        <Route path="/report" element={<ReportView />} />
        <Route path="/review" element={<ReviewScreen />} />
        <Route path="/progress" element={<ProgressScreen />} />
        <Route path="/progress/mentor" element={<MentorReport />} />
        <Route path="/progress/class" element={<ClassSummary />} />
        <Route path="/register" element={<RegisterScreen />} />
        <Route path="/account" element={<AccountScreen />} />
      </Routes>
      <BottomNav />
      <Notices />
    </>
  );
}

export default function App() {
  const lang = useLang();        // in the context below, so every screen re-renders when the language changes (text made with bi() too)
  const [teacher, setTeacher] = useState(() => {
    // a stored teacher without a sign-in token is a leftover from before sign-in existed: do not treat it as signed in
    try { return getToken() ? JSON.parse(localStorage.getItem('ankur_teacher')) : null; } catch { return null; }
  });
  const [currentPlan, setCurrentPlan] = useState(null);
  // the week is up and nobody renewed the session: the plans and entries on the phone stay, a banner asks her to sign in when she has a signal (services/session.js)
  const [sessionExpired, setSessionExpired] = useState(false);
  const [reauth, setReauth] = useState(false);
  useEffect(() => {
    const expired = () => setSessionExpired(true);
    window.addEventListener('ankur-session-expired', expired);
    return () => window.removeEventListener('ankur-session-expired', expired);
  }, []);
  useEffect(() => { const w = watchForUpdates(); return () => w.stop(); }, []);      // ask for a new copy of the app on opening and whenever she comes back to it (services/version.js)
  useEffect(() => { probe(); }, []);            // on opening: can the server be reached? (a service worker can open the app with no network at all)
  const [selectedDomain, setSelectedDomain] = useState('numeracy');
  const [names, setNames] = useState({});        // {class number: name}: the teacher's own screens only, never sent to the AI
  const refreshNames = () => { if (teacher && teacher.teacher_id && getToken()) getNames(teacher.teacher_id).then(setNames).catch(() => setNames({})); };
  useEffect(() => { if (teacher && teacher.teacher_id && getToken()) refreshNames(); else setNames({}); }, [teacher && teacher.teacher_id]);
  // at sign-in (and on opening, signed in): the plans for use with no connection, in the background (offline/prepareNow.js). Not before the new password or the consent.
  const ready = !!(teacher && teacher.teacher_id && !teacher.must_change_pin && !teacher.consent_needed);
  useEffect(() => { if (ready && getToken()) prepareOffline(teacher.teacher_id); }, [ready, teacher && teacher.teacher_id, sessionExpired]);       // sessionExpired: after signing in again, prepare at once
  // plans made with no connection are sent at opening, at sign-in, and whenever the connection comes back (offline/prepareNow.js sendOffline)
  useEffect(() => {
    if (!ready || !getToken()) return undefined;
    const id = teacher.teacher_id;
    const sendAll = () => { sendOffline(id); sendReviewRecords(id); };       // plans, then the Review's decisions, marks and scores saved with no connection (item 11)
    sendAll();
    return subscribe(() => { if (isOnline()) sendAll(); });
  }, [ready, teacher && teacher.teacher_id, sessionExpired]);       // sessionExpired going back to false (she signed in again): what was waiting is sent at once
  // a session in use is renewed while the phone is online (at most twice a day), so the week never ends under a teacher who uses the app (services/session.js)
  useEffect(() => {
    if (!ready || !getToken()) return undefined;
    const run = () => renewIfDue({ api: { refreshSession }, apply: renewToken, online: isOnline, hasToken: () => !!getToken() });
    run();
    const off = subscribe(() => { if (isOnline()) run(); });
    const onVisible = () => { if (typeof document !== 'undefined' && document.visibilityState === 'visible') run(); };
    document.addEventListener('visibilitychange', onVisible);
    return () => { off(); document.removeEventListener('visibilitychange', onVisible); };
  }, [ready, teacher && teacher.teacher_id]);
  // once sent, the screen holding that plan shows the STORED one (the server's copy, with which the review works)
  const planRef = useRef(currentPlan);
  useEffect(() => { planRef.current = currentPlan; }, [currentPlan]);
  useEffect(() => {
    const onSent = (e) => {
      const cur = planRef.current;
      const mine = cur && cur.offline && (e.detail || []).find((r) => r.status !== 'waiting' && r.status !== 'refused' && r.plan.offline && r.plan.offline.client_id === cur.offline.client_id);
      if (mine && teacher) getCachedPlan(teacher.teacher_id, cur.plan_date, cur.domain_id).then(setCurrentPlan).catch(() => {});
    };
    window.addEventListener(SENT_EVENT, onSent);
    return () => window.removeEventListener(SENT_EVENT, onSent);
  }, [teacher && teacher.teacher_id]);

  // a sign-in (the LoginScreen, the password change): she is signed in again, so the "ended" notice goes; a DIFFERENT teacher starts with nothing of the last one's in memory
  const setTeacherSignedIn = (t) => {
    if (t) {
      if (teacher && t.teacher_id && teacher.teacher_id && t.teacher_id !== teacher.teacher_id) { setCurrentPlan(null); setNames({}); }
      setSessionExpired(false); setReauth(false);
    }
    setTeacher(t);
  };
  const logout = () => { clearOfflineOutbox(); setToken(null); setTeacher(null); setCurrentPlan(null); setNames({}); setSessionExpired(false); setReauth(false); };       // the Profile screen asked first if a plan made offline was not yet sent
  useEffect(() => {      // the session ended (expired, or the password was changed elsewhere), or a reset by the school leader made a new password necessary
    const ended = () => { setToken(null); setTeacher(null); setSessionExpired(false); setReauth(false); };
    const mustChange = () => setTeacher(t => (t ? { ...t, must_change_pin: true } : t));
    window.addEventListener('ankur-auth-ended', ended);
    window.addEventListener('ankur-pin-change', mustChange);
    return () => { window.removeEventListener('ankur-auth-ended', ended); window.removeEventListener('ankur-pin-change', mustChange); };
  }, []);

  useEffect(() => {
    if (teacher) localStorage.setItem('ankur_teacher', JSON.stringify(teacher));
    else localStorage.removeItem('ankur_teacher');
  }, [teacher]);

  return (
    <AuthContext.Provider value={{ teacher, setTeacher: setTeacherSignedIn, sessionExpired, reauth, setReauth, currentPlan, setCurrentPlan, selectedDomain, setSelectedDomain, names, refreshNames, logout, lang }}>
      <BrowserRouter>
        <AppShell />
      </BrowserRouter>
    </AuthContext.Provider>
  );
}
