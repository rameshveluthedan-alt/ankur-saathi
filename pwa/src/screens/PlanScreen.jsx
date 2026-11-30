import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../App';
import { getCompetencies, getGroups, generatePlan, getGroupProposal, getLadder, getCachedPlan } from '../services/api';
import GroupSkillsPanel from '../components/GroupSkillsPanel';
import GroupSkillsDrawer from '../components/GroupSkillsDrawer';
import { initialRows, buildGenerateOptions, summarize, panelStatus } from '../services/groupSkills';
import { TAB_RESELECT_EVENT } from '../services/tabs';
import { useOnline } from '../components/OfflineBanner';
import { useUnsaved } from '../services/unsaved';
import { GROUP_LABELS } from '../tiers';
import Bi from '../components/Bi';
import { bi } from '../services/language';
import { notify } from '../services/notify';
import { friendlyError } from '../services/errors';
import { localToday } from '../services/today';
import SessionLength from '../components/SessionLength';
import OfflineReady from '../components/OfflineReady';
import { prepareOffline } from '../offline/prepareNow';
import { useOfflineMeta } from '../offline/useOfflineMeta';
import { appStore } from '../offline/store';
import { statusOf, rememberSkills, cachedPlanLists, findPrepared, makeOfflinePlan, saveOfflinePlan, newClientId, offlineChoice, panelEdited } from '../offline/offlinePlans';
import { getSessionMinutes, setSessionMinutes } from '../services/preferences';
import ReplacePlanDialog from '../components/ReplacePlanDialog';
import SuggestedSkill from '../components/SuggestedSkill';
import PilotFlag from '../components/PilotFlag';
import { CHANNELS } from '../services/reviewWays';
import { planMinutes, PRESETS } from '../services/planMinutes';

const GRADE_LABELS = { balvatika: 'BV', grade_1: 'G1', grade_2: 'G2', grade_3: 'G3' };
const GRADE_LABELS_HI = { balvatika: 'बालवाटिका', grade_1: 'कक्षा 1', grade_2: 'कक्षा 2', grade_3: 'कक्षा 3' };
const GRADE_ORDER = ['balvatika', 'grade_1', 'grade_2', 'grade_3'];
// Generating a plan takes about a minute (measured: 59-82 s). Tell the teacher, and reassure if it runs long.
const SLOW_AFTER_S = 100;

// how a skill is checked at the Review, on every skill of the list (the same icons and words as the Review's three ways, services/reviewWays.js)
const MODE = {
  observed:     { icon: '✓',  id: 'observed', short: { hi: 'देखकर', en: 'observe' } },
  oral_reading: { icon: '⏱️', id: 'orf',      short: { hi: 'पढ़कर', en: 'read aloud' } },
  written:      { icon: '📸', id: 'photo',    short: { hi: 'फ़ोटो', en: 'photo' } },
};
const modeOf = (c) => MODE[c.assessment_modality] || MODE.written;
const fmtClock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

const PLAN_FAILED = { hi: 'योजना नहीं बन सकी', en: 'The plan could not be made' };

const GROUP_SHORT = { beginner: 'शु', progressor: 'प्र', proficient: 'द' };

export default function PlanScreen() {
  const { teacher, selectedDomain, setSelectedDomain, setCurrentPlan } = useAuth();
  const navigate = useNavigate();
  const [competencies, setCompetencies] = useState([]);
  const [groups, setGroups] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  useUnsaved('plan', generating);           // a plan being made (up to a minute): a refresh would stop waiting for it (services/unsaved.js)
  const [aiDown, setAiDown] = useState(false);                    // the AI could not be reached (its limit, a key problem, an outage): a banner offers the quick plan, in place
  const [quick, setQuick] = useState(false);                     // the plan being made is the "⚡" quick plan (seconds, not a minute)
  const pendingSource = useRef(null);                            // the "⚡" choice survives the "replace?" / "could not check" question
  const online = useOnline();            // Generate needs the internet: it is off, with a reason, when there is none
  // with no connection, only the skills the server prepared can be planned (docs/drafts/OFFLINE_ASSEMBLER_PLAN.md, decision 5)
  const offlineMeta = useOfflineMeta(selectedDomain);
  const offlineStatus = statusOf(offlineMeta);
  const offlineSkills = new Set(offlineStatus.skills || []);          // every skill once the download is complete; fewer while it is under way
  const offlineReady = offlineSkills.size > 0;
  const [elapsed, setElapsed] = useState(0);
  const [gradeFilter, setGradeFilter] = useState(null);
  const [sessionMinutes, setSessionMinutesState] = useState(getSessionMinutes);      // today's time: the last choice on this device, 90 on first use
  const chooseMinutes = (m) => { setSessionMinutes(m); setSessionMinutesState(m); };
  // each group's skill for today, and the re-teach choice (see services/groupSkills.js)
  const [proposal, setProposal] = useState(null);
  const [ladder, setLadder] = useState(null);
  const [rows, setRows] = useState(null);
  const [reteach, setReteach] = useState({});
  const [drawerOpen, setDrawerOpen] = useState(false);          // the group panel is a drawer in the bottom bar: it opens in place, the page never scrolls
  const [panelFailed, setPanelFailed] = useState(false);
  const loadingPanel = panelStatus({ selectedId, rows, failed: panelFailed }) === 'loading';      // a skill was just chosen: its groups are still coming
  const pendingReteach = useRef([]);       // groups to tick once the skill the teacher just chose has loaded ("re-teach instead?")
  const selectSkill = (id, opts) => { pendingReteach.current = (opts && opts.reteach) || []; setSelectedId(id); };
  // today's plan in this subject, if one is already made: { status: 'checking' | 'none' | 'exists' | 'unknown', plan }. While it exists the screen is LOCKED (a status card,
  // no picker): making a new plan replaces it, so the teacher is asked first, and "हाँ, बदलें" only unlocks the picker (nothing is generated until she taps Generate).
  const [existing, setExisting] = useState({ status: 'checking', plan: null });
  const [unlocked, setUnlocked] = useState(false);
  const [dialog, setDialog] = useState(null);           // null | 'plan' | 'unknown'
  const [unlockHint, setUnlockHint] = useState(false);
  const [unknownOk, setUnknownOk] = useState(false);     // the check failed and the teacher chose to generate anyway
  const locked = existing.status === 'exists' && !unlocked;

  useEffect(() => {
    setLoading(true);
    setSelectedId(null);
    Promise.all([
      getCompetencies(selectedDomain),
      getGroups(teacher.teacher_id, selectedDomain),
    ]).then(([compData, groupData]) => {
      setCompetencies(compData.competencies || []);
      setGroups(groupData.groups || []);
      setLoading(false);
      appStore().then((s) => rememberSkills(s, selectedDomain, compData.competencies)).catch(() => {});        // kept on the phone for the next time there is no connection
    }).catch(async () => {
      // no connection (or the server failed): the skill list and groups the phone kept, so the prepared plans can still be chosen
      try {
        const kept = await cachedPlanLists(await appStore(), selectedDomain);
        if (kept) { setCompetencies(kept.competencies); setGroups(kept.groups); }
      } catch { /* nothing kept: the list stays empty, as before */ }
      setLoading(false);
    });
  }, [selectedDomain, teacher.teacher_id]);

  // plans for use with no connection: prepared in the background while online (at most once a day unless the suggestions changed; offline/prepareNow.js)
  useEffect(() => { prepareOffline(teacher.teacher_id, [selectedDomain]); }, [selectedDomain, teacher.teacher_id]);

  // is there already a plan for today in this subject? (a 404 means none; any other failure means we cannot tell, so Generate asks first)
  useEffect(() => {
    let cancelled = false;
    setExisting({ status: 'checking', plan: null }); setUnlocked(false); setDialog(null); setUnlockHint(false); setUnknownOk(false);
    getCachedPlan(teacher.teacher_id, localToday(), selectedDomain)
      .then((plan) => { if (!cancelled) setExisting({ status: 'exists', plan }); })
      .catch((e) => { if (!cancelled) setExisting({ status: e && e.status === 404 ? 'none' : 'unknown', plan: null }); });
    return () => { cancelled = true; };
  }, [selectedDomain, teacher.teacher_id]);

  // "हाँ, बदलें": unlock, with the plan's skill (and its length, when it is one of the three) already chosen, so Generate unchanged makes the same skill again
  const unlock = () => {
    setDialog(null); setUnlocked(true); setUnlockHint(true); setGradeFilter(null);
    const m = planMinutes(existing.plan);
    if (m && PRESETS.includes(m.minutes)) setSessionMinutesState(m.minutes);        // shown, not saved as the phone's choice
    if (existing.plan && existing.plan.selected_competency_id) selectSkill(existing.plan.selected_competency_id);
  };
  // "योजना खोलें →": put THIS plan in place first (the app may hold another subject's), then go to it
  const openPlan = () => { setCurrentPlan(existing.plan); navigate('/yojana'); };

  // what the teacher decided at the last review: it fills in the suggestions (if it cannot be fetched, the panel simply has none)
  useEffect(() => {
    setProposal(null);
    getGroupProposal(teacher.teacher_id, selectedDomain, today).then(setProposal).catch(() => setProposal(null));
  }, [selectedDomain, teacher.teacher_id]);

  // the skills the plan derives for the groups when this skill is selected: the panel starts from them
  useEffect(() => {
    if (!selectedId) { setLadder(null); setRows(null); setReteach({}); setPanelFailed(false); return undefined; }
    // clear the PREVIOUS skill's groups at once: until the new ones arrive nothing is shown or used (before, the bar showed them, and Generate could combine the new skill with the old groups)
    setLadder(null); setRows(null); setReteach({}); setPanelFailed(false);
    let cancelled = false;
    getLadder(selectedId).then((l) => {
      if (cancelled) return;
      const init = initialRows({ ladder: l, proposal, selectedId });
      pendingReteach.current.forEach((g) => { if (init.rows[g] && init.rows[g].previous) init.reteach[g] = true; });
      pendingReteach.current = [];
      setLadder(l); setRows(init.rows); setReteach(init.reteach);
    }).catch(() => { if (!cancelled) { setLadder(null); setRows(null); setReteach({}); setPanelFailed(true); } });
    return () => { cancelled = true; };
  }, [selectedId, proposal]);

  // tapping the Plan tab again (we are already on this screen) goes back to choosing a skill: the drawer closes and the choice is cleared. Never while a plan is being generated.
  useEffect(() => {
    const onReselect = (e) => { if (e.detail === '/' && !generating) { setDrawerOpen(false); setSelectedId(null); } };
    window.addEventListener(TAB_RESELECT_EVENT, onReselect);
    return () => window.removeEventListener(TAB_RESELECT_EVENT, onReselect);
  }, [generating]);

  // running timer while a plan is being generated (counts from the real clock, so a throttled tab stays accurate)
  useEffect(() => {
    if (!generating) { setElapsed(0); return undefined; }
    const start = Date.now();
    const id = setInterval(() => setElapsed(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(id);
  }, [generating]);

  const today = localToday();

  const handleGenerate = async (confirmed, sourceArg) => {         // confirmed === true: the teacher answered the "could not check" question with yes; sourceArg 'library': the "⚡" quick plan
    if (loadingPanel) return;
    if (!selectedId) return;
    if (sourceArg !== undefined) pendingSource.current = sourceArg || null;
    if (locked) { setDialog('plan'); return; }
    if (existing.status === 'unknown' && !unknownOk && confirmed !== true) { setDialog('unknown'); return; }       // we could not tell whether a plan exists: never replace one silently
    const source = pendingSource.current;
    pendingSource.current = null;
    if (!online) {           // no connection: the plan the server prepared for this choice (docs/drafts/OFFLINE_ASSEMBLER_PLAN.md, step 3)
      if (!offlineReady) return;
      try {
        const panelReady = !!(rows && ladder);
        const choice = offlineChoice({ meta: offlineMeta, competencyId: selectedId, panelReady, edited: panelEdited(rows, reteach), options: buildGenerateOptions({ rows, reteach, groups, ready: panelReady }) });
        const store = await appStore();
        const found = await findPrepared(store, { domain: selectedDomain, minutes: sessionMinutes, competencyId: selectedId, ...choice });
        if (!found) {
          notify(bi('इस चुनाव की बिना-इंटरनेट योजना फ़ोन पर नहीं है। सुझाए गए समूह-कौशल रखें, या इंटरनेट मिलने पर योजना बनाएँ।',
                    'This choice was not prepared for use with no internet. Keep the suggested group skills, or make the plan when online.'), 'error');
          return;
        }
        const plan = makeOfflinePlan(found.record.result, { date: today, clientId: newClientId(), teacherId: teacher.teacher_id, groups: offlineMeta && offlineMeta.groups });
        await saveOfflinePlan(store, plan);
        setCurrentPlan(plan);
        navigate('/yojana');
      } catch (e) {
        notify(friendlyError(e, PLAN_FAILED), 'error');
      }
      return;
    }
    setQuick(source === 'library');
    setGenerating(true);
    try {
      // with the panel shown, the teacher's choices go with the request; without it (the suggestions could not be loaded) the plan decides, as before
      const options = buildGenerateOptions({ rows, reteach, groups, ready: !!(rows && ladder) });
      // replace: only when the teacher said so ("हाँ, बदलें", or "हाँ, बनाएँ" when the check failed); without it the server never replaces an existing plan
      const replace = (existing.status === 'exists' && unlocked) || (existing.status === 'unknown' && (unknownOk || confirmed === true));
      const plan = await generatePlan(teacher.teacher_id, selectedId, selectedDomain, today, { ...options, sessionMinutes, ...(replace ? { replace: true } : {}), ...(source === 'library' ? { source: 'library' } : {}) });      // the plan is laid out for today's time
      setCurrentPlan(plan);
      setUnlockHint(false);
      setAiDown(false);
      prepareOffline(teacher.teacher_id, [selectedDomain]);        // the new plan may change what is suggested next: the offline plans follow it
      navigate('/yojana');
    } catch (e) {
      if (e.code === 'plan_exists') {    // a plan appeared since this screen opened (another phone, another tab): show it and ask, never a raw error
        try {
          const found = await getCachedPlan(teacher.teacher_id, today, selectedDomain);
          setExisting({ status: 'exists', plan: found }); setUnlocked(false); setUnlockHint(false); setDrawerOpen(false); setDialog('plan');
        } catch (e2) { notify(friendlyError(e2, PLAN_FAILED), 'error'); }
      } else if (e.code === 'library_unavailable') {      // the "⚡" plan cannot be built from the library for this choice: use the main button
        notify(friendlyError(e, PLAN_FAILED, { 409: { hi: "इस कौशल के लिए तैयार हिस्सों से योजना नहीं बन सकी: '📋 आज की योजना बनाएँ' दबाएँ।",
                                                    en: "A quick plan can't be made for this skill from the ready-made pieces: use 'Create today's plan'." } }), 'error');
      } else if (e.code === 'ai_unavailable') {      // the AI provider is not answering: not a server fault, and the quick plan (no AI) is one tap away
        setAiDown(true);
      } else if (e.code === 'ai_cap') {        // the AI limit was reached: say why, and which skills still have a recorded sample plan
        const samples = (e.detail && e.detail.sample_skills) || [];
        notify(e.message + (samples.length ? `\n\n${bi('इन कौशलों की नमूना योजना उपलब्ध है', 'Ready-made plans are available for')}: ${samples.join(', ')}` : ''), 'error');
      } else {
        notify(friendlyError(e, PLAN_FAILED), 'error');
      }
    }
    setGenerating(false);
  };

    const selectedSkill = competencies.find(c => c.id === selectedId);

  const filtered = gradeFilter ? competencies.filter(c => c.grade_level === gradeFilter) : competencies;
  const grouped = {};
  filtered.forEach(c => { if (!grouped[c.grade_level]) grouped[c.grade_level] = []; grouped[c.grade_level].push(c); });

  return (
    <div className="screen">
      <div className="screen-header">
        <h1>🎯 <Bi hi="योजना बनाएँ" en="Plan a lesson" inline /></h1>
        {/* Profile is the 👤 tab in the bottom bar, so there is no second Profile button here */}
        <button type="button" className="btn btn-secondary btn-small" onClick={() => navigate('/register')} data-testid="open-register">👥 <Bi hi="कक्षा रजिस्टर" en="Class register" inline /></button>
      </div>

      {/* after "हाँ, बदलें": the screen is unlocked; nothing has been replaced yet */}
      {unlockHint && (
        <div data-testid="unlock-hint" style={{ display: 'flex', alignItems: 'flex-start', gap: 8, background: 'var(--green-bg)', borderRadius: 8, padding: '6px 10px', marginBottom: 10, fontSize: '0.8125rem', color: 'var(--text-secondary)' }}>
          <span style={{ flex: 1 }}><Bi hi="✓ अब आप बदलाव कर सकते हैं। नई योजना बनाने के लिए '📋 आज की योजना बनाएँ' दबाएँ।" en="Change the skill or the time, then press 'Create today's plan'." /></span>
          <button type="button" data-testid="unlock-hint-close" aria-label="बंद करें" onClick={() => setUnlockHint(false)}
            style={{ background: 'none', border: 'none', fontSize: '1rem', minWidth: 44, minHeight: 44, margin: '-10px -8px', cursor: 'pointer', color: 'inherit' }}>✕</button>
        </div>
      )}

      {!teacher.total_children && (
        <div className="card" style={{ borderLeft: '4px solid var(--info)', background: 'var(--info-bg)' }} data-testid="empty-class">
          <h3 style={{ marginBottom: 4 }}><Bi hi="आपकी कक्षा में अभी कोई बच्चा नहीं है" en="No children in your class yet" /></h3>
          <p style={{ fontSize: '0.8125rem', marginBottom: 8 }}>
            <Bi hi="पहले अपनी कक्षा का रजिस्टर अपलोड करें, फिर आपके समूहों के लिए योजनाएँ बन सकेंगी।" en="Upload your class register first, then plans can be made for your groups." />
          </p>
          {/* a plan can still be made with no children, but it is a guess: the groups are empty and the Beginner and Proficient skills are one step either side of the chosen skill (found 30 Nov: a pilot teacher's first plans were made before her register was uploaded, and felt too easy) */}
          <p style={{ fontSize: '0.8125rem', marginBottom: 8 }} data-testid="empty-class-guess">
            <Bi hi="अभी बनी योजना अंदाज़े से बनेगी, आपके बच्चों के स्तर के हिसाब से नहीं, इसलिए सवाल आपकी कक्षा के लिए आसान या कठिन हो सकते हैं।"
                en="A plan made now is a guess, not matched to your children's levels, so the questions may be too easy or too hard for your class." />
          </p>
          <button type="button" className="btn btn-primary" onClick={() => navigate('/register')} style={{ flexDirection: 'column', gap: 0 }}><Bi hi="कक्षा रजिस्टर अपलोड करें" en="Upload class register" /></button>
        </div>
      )}

      <div className="domain-tabs">
        <button className={`domain-tab ${selectedDomain === 'numeracy' ? 'active' : ''}`}
          onClick={() => setSelectedDomain('numeracy')}><Bi hi="गणित" en="Maths" inline /></button>
        <button className={`domain-tab ${selectedDomain === 'r1_literacy' ? 'active' : ''}`}
          onClick={() => setSelectedDomain('r1_literacy')}><Bi hi="हिंदी" en="Hindi" inline /></button>
      </div>


      {existing.status === 'checking' && (
        <div className="loading" data-testid="plan-checking"><div className="spinner" /><span><Bi hi="आज की योजना देखी जा रही है…" en="Checking for today's plan" inline /></span></div>
      )}

      {/* today's plan is already made: a status card instead of the picker (the plan itself is on आज की योजना) */}
      {locked && (() => {
        const p = existing.plan || {};
        const skill = competencies.find((c) => c.id === p.selected_competency_id);
        const m = planMinutes(p);
        return (
          <div className="card" data-testid="plan-status" style={{ padding: 12 }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
              <Bi hi="विषय" en="Subject" inline />: {selectedDomain === 'numeracy' ? <Bi hi="गणित" en="Maths" inline /> : <Bi hi="हिंदी" en="Hindi" inline />}
            </div>
            <div data-testid="locked-skill" data-locked="true" aria-disabled="true" style={{ marginTop: 6, fontSize: '0.9375rem' }}>
              <Bi hi="कौशल" en="Skill" inline />: <b style={{ fontFamily: 'monospace' }}>{p.selected_competency_id}</b> <span aria-label="locked">🔒</span>
              {skill && skill.name_hi && <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}><Bi hi={skill.name_hi} en={skill.name_en || skill.name_hi} inline /></div>}
            </div>
            {m && (
              <div data-testid="locked-time" data-locked="true" aria-disabled="true" style={{ marginTop: 4, fontSize: '0.9375rem' }}>
                <Bi hi="समय" en="Time" inline />: <b>{m.minutes} मिनट</b> <span aria-label="locked">🔒</span>
              </div>
            )}
            <div style={{ borderTop: '1px solid var(--border)', marginTop: 10, paddingTop: 10 }}>
              <div data-testid="plan-ready" style={{ fontWeight: 600, color: 'var(--green-dark)' }}><Bi hi="✓ आज की योजना बन चुकी है" en="Today's plan is ready" /></div>
              <button type="button" className="btn btn-primary" data-testid="open-plan" onClick={openPlan} style={{ marginTop: 8, flexDirection: 'column', gap: 0 }}>
                <Bi hi="योजना खोलें →" en="Open the plan" />
              </button>
            </div>
            <div style={{ borderTop: '1px solid var(--border)', marginTop: 10, paddingTop: 10 }}>
              <button type="button" className="btn btn-secondary" data-testid="replace-plan" onClick={() => setDialog('plan')} style={{ flexDirection: 'column', gap: 0 }}>
                <Bi hi="🪄 नई योजना बनाएँ" en="Make a new plan" />
              </button>
            </div>
          </div>
        );
      })()}

      {/* unlocked: the plan that a new one would replace is still there until Generate */}
      {existing.status === 'exists' && unlocked && (
        <div data-testid="plan-current" style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.8125rem', color: 'var(--text-secondary)', marginBottom: 10 }}>
          <span style={{ flex: 1 }}><Bi hi={`अभी की योजना: ${existing.plan.selected_competency_id} — नई योजना बनाने पर यह बदल जाएगी`} en="A new plan will replace today's plan" /></span>
          <button type="button" className="btn btn-secondary btn-small" data-testid="open-plan" onClick={openPlan}><Bi hi="योजना खोलें →" en="Open the plan" inline /></button>
        </div>
      )}
      {existing.status === 'unknown' && (
        <div data-testid="plan-check-failed" style={{ fontSize: '0.8125rem', color: 'var(--info)', background: 'var(--info-bg)', borderRadius: 8, padding: '6px 10px', marginBottom: 10 }}>
          <Bi hi="आज की योजना की जाँच नहीं हो सकी" en="Could not check for today's plan" />
        </div>
      )}

      {existing.status !== 'checking' && !locked && (<>
      {/* the Progressors' skill the last review points to: one tap, instead of searching the list */}
      {!loading && <SuggestedSkill proposal={proposal} competencies={competencies} selectedId={selectedId}
        onChoose={(id) => { setDrawerOpen(false); setGradeFilter(null); selectSkill(id); }} />}

      {/* how long the teacher has today: just above the skill list, so it is set before a skill is chosen */}
      <SessionLength value={sessionMinutes} onChange={chooseMinutes} disabled={generating} />
      <OfflineReady teacherId={teacher.teacher_id} domain={selectedDomain} />

      {groups.length > 0 && (
        <div className="card" style={{ padding: 12 }}>
          <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginBottom: 6 }}><Bi hi="वर्तमान समूह" en="Your groups" inline /></div>
          <div style={{ display: 'flex', gap: 8 }}>
            {groups.map(g => (
              <div key={g.label} style={{ flex: 1, textAlign: 'center' }}>
                <span className={`badge badge-${g.label}`}><Bi hi={GROUP_LABELS[g.label]?.hi} en={GROUP_LABELS[g.label]?.en} inline /></span>
                <div style={{ fontSize: '1.25rem', fontWeight: 700, marginTop: 4 }}>{g.count}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* one honest line instead of a label on every skill: the per-skill labels were out of date (99 of 101 "not yet tested", docs/KNOWN_ISSUES.md) */}
      <PilotFlag testid="pilot-plans" hi="योजनाएँ AI बनाता है और अभी परखी जा रही हैं; छह कौशलों की योजनाएँ टीम ने जाँची हैं। पढ़ाने से पहले योजना एक बार पढ़ लें।"
        en="Plans are written by the AI and still being tested; the team has reviewed the plans of six skills. Read the plan once before teaching." />


      <div style={{ display: 'flex', gap: 4, marginBottom: 12, flexWrap: 'wrap' }}>
        <button style={{ minHeight: 40, minWidth: 48, padding: '4px 12px', fontSize: '0.8125rem', borderRadius: 6, border: '1px solid var(--border)', background: !gradeFilter ? 'var(--green-dark)' : 'var(--surface)', color: !gradeFilter ? 'white' : 'var(--text)', cursor: 'pointer', fontFamily: 'inherit' }}
          onClick={() => setGradeFilter(null)}><Bi hi="सभी" en="All" inline /></button>
        {GRADE_ORDER.map(g => (
          <button key={g} style={{ minHeight: 40, minWidth: 48, padding: '4px 12px', fontSize: '0.8125rem', borderRadius: 6, border: '1px solid var(--border)', background: gradeFilter === g ? 'var(--green-dark)' : 'var(--surface)', color: gradeFilter === g ? 'white' : 'var(--text)', cursor: 'pointer', fontFamily: 'inherit' }}
            onClick={() => setGradeFilter(g)}>{GRADE_LABELS[g]}</button>
        ))}
      </div>

      {!loading && competencies.length > 0 && (
        <p data-testid="mode-key" style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', margin: '0 0 6px' }}>
          {CHANNELS.map((ch, k) => <span key={ch.id}>{k ? ' · ' : ''}{ch.icon} <Bi hi={ch.hi} en={ch.en} inline /></span>)}: <Bi hi="हर कौशल कैसे जाँचा जाता है" en="how each skill is checked" inline />
        </p>
      )}

      {loading ? (
        <div className="loading"><div className="spinner" /><span><Bi hi="लक्ष्य लोड हो रहे हैं..." en="Loading skills" inline /></span></div>
      ) : (
        <div>
          {GRADE_ORDER.filter(g => grouped[g]).map(grade => (
            <div key={grade}>
              <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-secondary)', padding: '8px 0 4px' }}>
                {GRADE_LABELS[grade]} <span className="hi">— {GRADE_LABELS_HI[grade]}</span>
              </div>
              {grouped[grade].map(c => (
                <div key={c.id} className={`competency-item ${selectedId === c.id ? 'recommended' : ''}`}
                  data-offline={!online ? (offlineSkills.has(c.id) ? 'ready' : 'unavailable') : undefined}
                  style={!online && !offlineSkills.has(c.id) ? { opacity: 0.45 } : undefined}
                  onClick={() => {
                    if (!online && !offlineSkills.has(c.id)) {      // offline: only a prepared skill can be planned (greyed, with the reason, never a dead end)
                      notify(bi('इस कौशल की बिना-इंटरनेट योजना अभी फ़ोन पर नहीं आई (डाउनलोड पूरा नहीं हुआ)। इंटरनेट मिलने पर योजना बनाएँ।',
                                "This skill's plan for use with no internet has not reached the phone yet (the download is not complete). Make the plan when online."), 'info');
                      return;
                    }
                    setDrawerOpen(false); setSelectedId(c.id);
                  }}>
                  <span className="competency-id">{c.id}</span>
                  <span className="competency-name">
                    {c.name_hi ? <Bi hi={c.name_hi} en={c.name_en} /> : c.name_en}
                  </span>
                  <span className="grade-tag" data-testid="skill-mode" data-mode={modeOf(c).id} style={{ textAlign: 'center', lineHeight: 1.2 }}>
                    {modeOf(c).icon}<br /><span style={{ fontSize: '0.55rem' }}><span className="hi">{modeOf(c).short.hi}</span><span className="en en-inline" lang="en" style={{ fontSize: '0.5rem' }}>{modeOf(c).short.en}</span></span>
                  </span>
                </div>
              ))}
            </div>
          ))}
        </div>
      )}

      {/* room for the fixed Generate bar, so it never covers the last skills in the list */}
      {selectedId && <div style={{ height: 160 }} aria-hidden="true" />}
      {selectedId && (
        <div style={{ position: 'fixed', bottom: 'calc(var(--nav-height) + var(--safe-bottom) + 8px)', left: 16, right: 16, maxWidth: 448, margin: '0 auto',
                      background: 'var(--bg)', borderRadius: 12, padding: 6, boxShadow: '0 -2px 10px rgba(0,0,0,0.08)' }}>
          {!generating && rows && ladder && groups.length > 0 && (
            <GroupSkillsDrawer open={drawerOpen} onToggle={() => setDrawerOpen((o) => !o)}
              summary={summarize(rows, reteach).map((s) => `${GROUP_SHORT[s.label]} ${s.skillId}${s.reteach ? '🔄' : ''}`).join(' · ')}>
              <GroupSkillsPanel
                groups={groups} competencies={competencies} ladder={ladder} selectedId={selectedId}
                rows={rows} setRows={setRows} reteach={reteach} setReteach={setReteach}
                onSelectSkill={selectSkill} hasHistory={!!(proposal && proposal.has_history)} previousDate={proposal && proposal.previous_date} disabled={generating}
              />
            </GroupSkillsDrawer>
          )}
          {generating && (
            <div style={{ fontSize: '0.75rem', textAlign: 'center', background: 'var(--green-bg)', borderRadius: 8, padding: '6px 10px', marginBottom: 6, color: 'var(--text-secondary)' }}>
              {quick
                ? <Bi hi="तैयार हिस्सों से योजना बन रही है: कुछ सेकंड।" en="Building the plan from ready-made pieces: a few seconds." />
                : elapsed < SLOW_AFTER_S
                ? <Bi hi="लगभग 1–1.5 मिनट लगते हैं। कृपया इस पेज को खुला रखें।" en="Takes about 1–1.5 minutes. Please keep this page open." />
                : <Bi hi="थोड़ा और समय लग रहा है, कृपया प्रतीक्षा करें।" en="Taking a little longer. Please keep waiting." />}
            </div>
          )}
          {!online && !generating && (
            <div data-testid="generate-offline" data-ready={offlineReady ? 'true' : 'false'} style={{ fontSize: '0.75rem', textAlign: 'center', background: '#E8EEF4', color: '#26405A', borderRadius: 8, padding: '6px 10px', marginBottom: 6 }}>
              {offlineReady
                ? <Bi hi="📴 बिना इंटरनेट: फ़ोन पर पहले से तैयार योजना खुलेगी (तैयार हिस्सों से)।" en="No internet: the plan prepared on this phone opens (from ready-made pieces)." />
                : <Bi hi="योजना बनाने के लिए इंटरनेट चाहिए।" en="Making a plan needs the internet." />}
            </div>
          )}
          <button className="btn btn-primary" onClick={() => handleGenerate(undefined, null)} disabled={generating || loadingPanel || (!online && !offlineReady)}
            style={generating ? { opacity: 1, cursor: 'wait' } : undefined}>
            {generating ? (
              <><div className="spinner" style={{ width: 20, height: 20, borderWidth: 2 }} /> <Bi hi="योजना बन रही है..." en="Making the plan…" inline /> {fmtClock(elapsed)}</>
            ) : loadingPanel ? (
              <Bi hi="समूहों के कौशल लोड हो रहे हैं…" en="Loading the groups" inline />
            ) : (
              <>📋 <Bi hi="आज की योजना बनाएँ" en="Create today's plan" inline /> → {selectedId}</>
            )}
          </button>
          {aiDown && online && !generating && (
            <div data-testid="ai-down" role="alert" style={{ background: 'var(--info-bg)', borderLeft: '4px solid var(--info)', borderRadius: 8, padding: '8px 10px', marginTop: 8, fontSize: '0.8125rem' }}>
              <p style={{ margin: '0 0 6px' }}><Bi hi="AI अभी उपलब्ध नहीं है। तैयार हिस्सों से योजना बन सकती है: उसमें AI नहीं लगता और कुछ ही सेकंड लगते हैं।" en="The AI is not available right now. A plan can be made from the ready-made pieces: it needs no AI and takes a few seconds." /></p>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <button type="button" className="btn btn-primary btn-small" data-testid="ai-down-quick" onClick={() => handleGenerate(undefined, 'library')} style={{ flex: 1, minHeight: 44 }}>
                  ⚡ <Bi hi="तैयार हिस्सों से योजना बनाएँ" en="Make a quick plan instead" inline />
                </button>
                <button type="button" className="btn btn-secondary btn-small" data-testid="ai-down-close" aria-label="बंद करें" onClick={() => setAiDown(false)} style={{ minHeight: 44, minWidth: 44 }}>✕</button>
              </div>
            </div>
          )}
          {/* the second choice (decision 9): a plan from the block library in seconds, with no AI call. Offline the main button already does this from the phone. */}
          {online && !generating && (
            <button type="button" className="btn btn-secondary btn-small" data-testid="quick-plan" onClick={() => handleGenerate(undefined, 'library')} disabled={loadingPanel}
              style={{ width: '100%', marginTop: 6, minHeight: 44 }}>
              ⚡ <Bi hi="तैयार हिस्सों से जल्दी योजना (AI के बिना, कुछ सेकंड)" en="Quick plan from ready-made pieces (no AI, a few seconds)" inline />
            </button>
          )}
        </div>
      )}
      </>)}

      {dialog && (
        <ReplacePlanDialog kind={dialog} evidence={existing.plan}
          onKeep={() => setDialog(null)}
          onReplace={() => { if (dialog === 'unknown') { setDialog(null); setUnknownOk(true); handleGenerate(true); } else unlock(); }} />
      )}
    </div>
  );
}
