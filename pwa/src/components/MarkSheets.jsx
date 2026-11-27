import React, { useState } from 'react';
import { useUnsaved } from '../services/unsaved';
import { extrasNote } from '../services/scoreLine';
import Bi from './Bi';
import { RESULT_WORD } from './ReviewConfirm';
import { saveMarks } from '../offline/reviewQueue';
import { friendlyError } from '../services/errors';
import { bi } from '../services/language';

/**
 * The optional way beside the photo (handover item 25): the teacher marks the children's worksheets herself, problem by problem, with no AI and no cost.
 * One card per child: a row per problem with the answer key beside it (her screen only), ✓ right / ✗ wrong / – not done; for a wrong answer the mistake she picks
 * from the skill's own list, "the child copied the question wrongly" (left out of the score), or "a careless slip / not sure". Saved one child at a time, so a
 * long list never loses what is done; with no connection it is kept on the phone and sent later (offline/reviewQueue.js). The server scores it with the SAME
 * code as a photo's results, so the level, the mistake patterns, the class summary and tomorrow's plan work as usual.
 *
 * props: teacherId, date, domain, level, competencyId, sheet ({ required_count, problems: [{ number, problem_hi, answer, diagnostic_for_misconception }] }),
 *        mistakes ([{ id, name_hi, name_en }]), rolls (the children to mark), done (rolls already recorded today), names ({ roll: name }, her screens only),
 *        onSaved(result | null, { queued }) after each save.
 */
const COPIED = 'copied';
const grey = { fontSize: '0.75rem', color: 'var(--text-secondary)' };

export function coreNumbers(sheet) {
  const rc = Number(sheet && sheet.required_count);
  return ((sheet && sheet.problems) || []).map((p) => p.number).filter((n) => Number.isInteger(n) && (!rc || n <= rc));
}

/** The request for one child from her taps: every problem she touched, in order; a mistake only with a wrong answer. */
export function marksBody({ domain, competencyId, level, roll, sheet, marks, why }) {
  const problems = ((sheet && sheet.problems) || []).filter((p) => marks[p.number]).map((p) => {
    const result = marks[p.number];
    const mistake = result === 'wrong' && why[p.number] ? why[p.number] : null;
    return { number: p.number, result, ...(mistake ? { mistake } : {}) };
  });
  return { domain_id: domain, competency_id: competencyId, worksheet_level: level, children: [{ roll_number: Number(roll), problems }] };
}

export default function MarkSheets({ teacherId, date, domain, level, competencyId, sheet, mistakes = [], rolls = [], done = [], names = {}, onSaved }) {
  const [open, setOpen] = useState(null);                 // the child whose sheet is open
  const [marks, setMarks] = useState({});                 // { roll: { problemNumber: 'right' | 'wrong' | 'blank' } }
  const [why, setWhy] = useState({});                     // { roll: { problemNumber: mistake id | 'copied' | '' } }
  const [saved, setSaved] = useState({});                 // { roll: the line shown after her save }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  // marks tapped for a child and not yet saved are what a refresh would lose (services/unsaved.js)
  useUnsaved('marks', Object.entries(marks).some(([roll, m]) => !saved[roll] && Object.values(m || {}).some(Boolean)));
  const problems = (sheet && sheet.problems) || [];
  const core = coreNumbers(sheet);
  const doneSet = new Set((done || []).map(Number));
  const sorted = [...new Set((rolls || []).map(Number))].sort((a, b) => a - b);

  const setMark = (roll, n, value) => { setMarks((m) => ({ ...m, [roll]: { ...(m[roll] || {}), [n]: (m[roll] || {})[n] === value ? undefined : value } })); setError(''); };
  const setWhyOf = (roll, n, value) => setWhy((w) => ({ ...w, [roll]: { ...(w[roll] || {}), [n]: value } }));
  const allRight = (roll) => setMarks((m) => ({ ...m, [roll]: { ...(m[roll] || {}), ...Object.fromEntries(core.map((n) => [n, 'right'])) } }));
  const complete = (roll) => core.length > 0 && core.every((n) => (marks[roll] || {})[n]);

  const save = async (roll) => {
    setBusy(true); setError('');
    try {
      const body = marksBody({ domain, competencyId, level, roll, sheet, marks: marks[roll] || {}, why: why[roll] || {} });
      const r = await saveMarks(teacherId, date, body);
      const child = r.result && (r.result.per_child || []).find((c) => Number(c.roll_number) === Number(roll));
      const word = child && RESULT_WORD[child.status];
      const line = r.queued ? bi('📴 फ़ोन पर सहेजा गया; इंटरनेट आते ही भेजा जाएगा', 'Saved on this phone; sent when the internet is back')
        : child && child.accuracy != null ? `✓ ${Math.round(child.accuracy * 100)}% ${bi('मुख्य सवाल', 'core')}${word ? ` · ${bi(word.hi, word.en)}` : ''}${extrasNote(child) ? ` · ${extrasNote(child)}` : ''}${(child.copy_errors || []).length ? ` · ${bi(`${child.copy_errors.length} सवाल गिना नहीं गया (गलत उतारा)`, `${child.copy_errors.length} not counted (copied wrongly)`)}` : ''}`
        : bi('✓ सहेजा गया', '✓ Saved');
      setSaved((s) => ({ ...s, [roll]: line }));
      setOpen(null);
      if (onSaved) onSaved(r.result, { queued: r.queued, roll });
    } catch (e) {
      setError(friendlyError(e, { hi: 'वर्कशीट दर्ज नहीं हो सकी', en: 'The worksheet could not be recorded' }));
    }
    setBusy(false);
  };

  if (!problems.length) return null;
  const btn = (on, color) => ({ minHeight: 44, minWidth: 44, borderRadius: 8, border: '1px solid var(--border)', fontWeight: 700, fontSize: '1rem', background: on ? color : 'var(--surface)', color: on ? 'white' : 'var(--text)' });

  return (
    <div data-testid="mark-sheets" className={`tier-${level}`}>
      <p style={{ ...grey, margin: '4px 0 8px' }}>
        <Bi hi="हर बच्चे की कॉपी देखकर हर सवाल पर ✓ सही, ✗ गलत या – नहीं किया चुनें। गलत हो तो गलती बताएँ, ताकि कक्षा का सारांश और अगली योजना पहले जैसे बनें।"
            en="Look at each child's sheet and mark every problem: ✓ right, ✗ wrong, or – not done. For a wrong one, say the mistake, so the class summary and the next plan work as usual." />
      </p>
      {sorted.length === 0 && <p style={grey} data-testid="mark-none"><Bi hi="इस समूह के बच्चे नहीं मिले।" en="No children found for this group." /></p>}
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 8 }}>
        {sorted.map((r) => (
          <button key={r} type="button" data-testid={`mark-child-${r}`} className="chip" aria-pressed={open === r} onClick={() => setOpen(open === r ? null : r)}
            style={{ minHeight: 44, fontWeight: open === r ? 700 : 400 }}>
            {saved[r] || doneSet.has(r) ? '✓ ' : ''}{r}{names && names[r] ? ` · ${names[r]}` : ''}
          </button>
        ))}
      </div>
      {sorted.filter((r) => saved[r] && open !== r).map((r) => <div key={r} data-testid={`mark-saved-${r}`} style={{ ...grey, marginBottom: 2 }}><b><Bi hi="रोल" en="Roll" inline /> {r}</b>: {saved[r]}</div>)}
      {open != null && (
        <div className="card" data-testid={`mark-card-${open}`} style={{ marginTop: 8 }}>
          <div style={{ fontWeight: 600, marginBottom: 6 }}><Bi hi="रोल" en="Roll" inline /> {open}{names && names[open] ? ` · ${names[open]}` : ''}</div>
          {doneSet.has(open) && <div style={{ ...grey, marginBottom: 6 }} data-testid="mark-already"><Bi hi="इसका नतीजा आज दर्ज है; दोबारा सहेजने पर वह बदल जाएगा।" en="This child's result is already recorded today; saving again replaces it." /></div>}
          <button type="button" className="btn btn-secondary btn-small" data-testid={`mark-all-right-${open}`} onClick={() => allRight(open)} style={{ marginBottom: 8 }}>✓ <Bi hi="सब मुख्य सवाल सही" en="All core problems right" inline /></button>
          {problems.map((p) => {
            const mk = (marks[open] || {})[p.number];
            const isCore = core.includes(p.number);
            const hint = p.diagnostic_for_misconception;
            const ordered = hint ? [...mistakes.filter((m) => m.id === hint), ...mistakes.filter((m) => m.id !== hint)] : mistakes;
            return (
              <div key={p.number} data-testid={`mark-row-${open}-${p.number}`} style={{ padding: '6px 0', borderTop: '1px solid var(--border)' }}>
                <div style={{ fontSize: '0.875rem' }}>
                  <b>{p.number}.</b> {p.problem_hi}{!isCore && <span style={grey}> · <Bi hi="अतिरिक्त" en="extra" inline /></span>}
                  <span style={grey}> · <Bi hi="उत्तर" en="answer" inline />: <b data-testid={`mark-key-${p.number}`}>{p.answer}</b></span>
                </div>
                <div style={{ display: 'flex', gap: 6, marginTop: 4 }}>
                  <button type="button" data-testid={`mk-${open}-${p.number}-right`} aria-pressed={mk === 'right'} style={btn(mk === 'right', 'var(--green-dark)')} onClick={() => setMark(open, p.number, 'right')} aria-label={bi('सही', 'Right')}>✓</button>
                  <button type="button" data-testid={`mk-${open}-${p.number}-wrong`} aria-pressed={mk === 'wrong'} style={btn(mk === 'wrong', 'var(--danger)')} onClick={() => setMark(open, p.number, 'wrong')} aria-label={bi('गलत', 'Wrong')}>✗</button>
                  <button type="button" data-testid={`mk-${open}-${p.number}-blank`} aria-pressed={mk === 'blank'} style={btn(mk === 'blank', '#6B7A8C')} onClick={() => setMark(open, p.number, 'blank')} aria-label={bi('नहीं किया', 'Not done')}>–</button>
                </div>
                {mk === 'wrong' && (
                  <label style={{ display: 'block', marginTop: 6, fontSize: '0.8125rem' }}>
                    <Bi hi="क्या गलती हुई?" en="What was the mistake?" inline />
                    <select data-testid={`mk-why-${open}-${p.number}`} value={(why[open] || {})[p.number] || ''} onChange={(e) => setWhyOf(open, p.number, e.target.value)}
                      style={{ display: 'block', width: '100%', minHeight: 44, marginTop: 2, fontSize: '0.875rem' }}>
                      <option value="">{bi('लापरवाही की चूक / पक्का नहीं', 'A careless slip / not sure')}</option>
                      <option value={COPIED}>{bi('बच्चे ने सवाल गलत उतारा (स्कोर में नहीं गिना जाएगा)', 'The child copied the question wrongly (not counted in the score)')}</option>
                      {ordered.map((m) => <option key={m.id} value={m.id}>{bi(m.name_hi || m.name_en, m.name_en || m.name_hi)}{m.id === hint ? ` ★` : ''}</option>)}
                    </select>
                  </label>
                )}
              </div>
            );
          })}
          {error && <p role="alert" data-testid="mark-error" style={{ color: 'var(--danger)', fontSize: '0.8125rem', margin: '6px 0' }}>{error}</p>}
          <button type="button" className="btn btn-primary" data-testid={`mark-save-${open}`} disabled={busy || !complete(open)} onClick={() => save(open)} style={{ marginTop: 8 }}>
            {busy ? <Bi hi="सहेजा जा रहा है..." en="Saving" inline /> : <>✓ <Bi hi="इस बच्चे को सहेजें" en="Save this child" inline /></>}
          </button>
          {!complete(open) && <p style={{ ...grey, marginTop: 4 }} data-testid="mark-incomplete"><Bi hi="सहेजने के लिए सभी मुख्य सवालों पर निशान लगाएँ।" en="Mark every core problem to save." /></p>}
        </div>
      )}
    </div>
  );
}
