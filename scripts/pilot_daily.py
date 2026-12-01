#!/usr/bin/env python3
"""
The pilot's day at a glance (26 Nov). READ-ONLY: it only SELECTs; no AI, nothing is written.

  python scripts/pilot_daily.py --env-file backend/.env                       today (India time), every real school
  python scripts/pilot_daily.py --env-file backend/.env --date 2026-11-25     another day
  python scripts/pilot_daily.py --env-file backend/.env --school PILOT-01     one school
  python scripts/pilot_daily.py --env-file backend/.env --include-demo        also the demo and test accounts (left out by default)

For the live database run it through the Cloud SQL Auth Proxy, with the live DB_* settings in the env file (see docs/DEPLOY.md), the same way scripts/ai_usage.py is run.

What it shows, for the day (India time, 00:00 to 24:00):
  1. Accounts      who signed in (and how often), wrong passwords, locked accounts, teachers who have NEVER signed in, teachers quiet for 3 days or more
  2. Plans         every plan made that day: who, the subject and skill, how long, where it came from (AI / library / offline / sample), how long it took
  3. AI            calls and cost that day, by kind and by account (the meter, docs/AI_BUDGET.md)
  4. Review        per teacher: decisions recorded, children checked and how (photo, marked by the teacher, observation, reading aloud), and the levels given
  5. Class summary per skill that day: how many children are achieved / partly / not (counts only)
  2b. Plan checks  what the code checks found in those plans (kept with each plan since 1 Dec): what they repaired, and each warning left, once
  6. To follow up  the short list: never signed in, quiet, locked, wrong passwords, a temporary password still set after a sign-in, plans that came from the sample (AI limit), a photo batch with no plan,
                   a plan with a warning a teacher would trip over (a stray letter, a sheet that cannot catch its mistake, a missing or given-away answer, a self-correction)

PRIVACY: accounts are shown by employee code; children only as COUNTS. No child's name or roll number is printed (the server holds no names).
"""
import argparse
import asyncio
import collections
import os
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, os.path.dirname(__file__))

import anchor_common as ac

IST = timezone(timedelta(hours=5, minutes=30))
QUIET_DAYS = 3


def load_env(path):
    """Put KEY=VALUE lines of the env file into the environment (without overriding what is already set)."""
    if not path or not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip().upper(), v.strip().strip('"').strip("'"))


def code_of(identifier):
    """The employee code to show (an old account made before employee codes shows only the end of its number)."""
    from app.services.auth_service import display_code
    return display_code(identifier)


def hhmm(ts):
    return ts.astimezone(IST).strftime("%H:%M") if ts else "—"


def ago(ts, now):
    if not ts:
        return "never"
    d = (now - ts).days
    return "today" if d <= 0 and ts.astimezone(IST).date() == now.astimezone(IST).date() else (f"{d} day{'s' if d != 1 else ''} ago" if d >= 1 else "today")


def table(rows, headers, widths=None):
    """Print rows (lists of strings) in aligned columns."""
    if not rows:
        print("   (none)")
        return
    cols = list(zip(*([headers] + [[str(c) for c in r] for r in rows])))
    w = widths or [min(max(len(str(c)) for c in col), 44) for col in cols]
    fmt = "   " + "  ".join(f"{{:<{x}}}" for x in w)
    print(fmt.format(*headers))
    print(fmt.format(*["-" * x for x in w]))
    for r in rows:
        print(fmt.format(*[str(c)[:x] for c, x in zip(r, w)]))


def head(n, title):
    print(f"\n{n}. {title}\n" + "-" * (len(title) + 3))


def when_label(day, today):
    """'today' for the current India day, otherwise 'on 26 Nov' (a report about yesterday must not say 'today')."""
    return "today" if day == today else f"on {day.strftime('%d %b')}"


def replaced_plan_notes(plans, ai_calls, who):
    """One plan is kept per teacher, day and subject: making it again REPLACES the earlier one (its content, source and time taken; the Time shown stays that of the first).
    So a teacher with more AI plan calls than AI plans kept remade a plan, which is normal but explains the numbers. plans: rows with teacher_id and source; ai_calls: {teacher_id: n}."""
    kept = collections.Counter(p["teacher_id"] for p in plans if p["source"] == "ai")
    notes = []
    for t, n in sorted(ai_calls.items(), key=lambda x: who.get(x[0], "")):
        if t in who and n > kept.get(t, 0):
            notes.append(f"{who[t]}: {n} AI plan call(s), {kept.get(t, 0)} AI plan kept: a plan made again replaced the earlier one.")
    return notes


# What the plan checks found (plan_content._checks, kept since 1 Dec by services/plan_service.plan_checks). The kinds a teacher would trip over
# go to "To follow up"; the rest are shown once each, with the plans they were in.
WARNING_KINDS = (
    ("a letter of another script", "stray letter left in the Hindi", True),
    ("no question can show", "a sheet can no longer catch its mistake", True),
    ("answer missing", "a question with no answer", True),
    ("self-correction", "a self-correction left in the text", True),
    ("in an English-medium plan", "Hindi left in an English-medium plan", True),          # 1 Dec: an English-medium class cannot read it
    # shown, not followed up: it also fires on a multiple-choice question ("1 या 2 लिखें") and on an observed item where the teacher draws the number (1 Dec)
    ("states its own answer", "a question may give its answer away", False),
)


def warning_kind(w: str):
    """(label, serious) for one warning line."""
    for needle, label, serious in WARNING_KINDS:
        if needle in w:
            return label, serious
    return "other", False


def plan_check_lines(plans, who, limit=20):
    """The 'Plan checks' part of section 2, from rows with teacher_id, created_at, selected_competency_id, source and checks (the stored
    _checks, a dict or JSON text, or None for a plan made before 1 Dec). Returns (lines to print, follow-up items)."""
    import json as _json
    lines, follow, same = [], [], collections.OrderedDict()
    repaired, unknown = collections.Counter(), 0
    for p in plans:
        c = p["checks"]
        if isinstance(c, str):
            try:
                c = _json.loads(c)
            except ValueError:
                c = None
        if not isinstance(c, dict):
            unknown += 1
            continue
        tag = f"{who[p['teacher_id']]} {p['selected_competency_id']} {hhmm(p['created_at'])}"
        repaired.update(c.get("repaired") or {})
        serious = collections.Counter()
        for w in c.get("warnings") or []:
            same.setdefault(w, []).append(tag)
            label, bad = warning_kind(w)
            if bad:
                serious[label] += 1
        if serious:
            follow.append(f"{tag} ({p['source'] or '?'}): " + "; ".join(f"{k}" + (f" x{n}" if n > 1 else "") for k, n in serious.items())
                          + ": read the plan before it is taught (the warnings are listed in section 2).")
    checked = len(plans) - unknown
    lines.append(f"   {checked} plan(s) checked" + (f"; {unknown} made before the checks were kept" if unknown else "")
                 + (": the code repaired " + ", ".join(f"{k} {n}" for k, n in repaired.most_common()) if repaired else ""))
    if same:
        lines.append(f"   Warnings left (each said once, with the plans it was in; ! = a teacher would trip over it):")
        for w, tags in list(same.items())[:limit]:
            lines.append(f"   {'!' if warning_kind(w)[1] else '-'} {w[:180]}   [{', '.join(tags[:4])}{f' +{len(tags) - 4}' if len(tags) > 4 else ''}]")
        if len(same) > limit:
            lines.append(f"   ... and {len(same) - limit} more different warning(s)")
    elif checked:
        lines.append("   No warnings left.")
    return lines, follow


def temporary_password_items(teachers, ever, who):
    """Accounts that signed in at some time and still have the temporary password: they may not have finished choosing their own PIN."""
    return [f"{who[t['id']]} ({t['school_code']}) signed in (first on {ever[t['id']].astimezone(IST).strftime('%d %b')}) but still has the temporary password: "
            f"they may not have finished choosing their own PIN." for t in teachers if t["must_change_pin"] and t["id"] in ever]


async def run(db, day, school, include_demo):
    start = datetime(day.year, day.month, day.day, tzinfo=IST)
    end = start + timedelta(days=1)
    now = datetime.now(IST)
    when = when_label(day, now.date())

    where_t, args_t = ["TRUE"], []
    if not include_demo:
        where_t.append("NOT t.is_demo")
    if school:
        args_t.append(school)
        where_t.append(f"s.school_code = ${len(args_t)}")
    teachers = await db.fetch(f"""SELECT t.id, t.phone_hash, t.role, t.is_demo, t.last_active_at, t.created_at, t.locked_until, t.must_change_pin, s.school_code,
                                         (SELECT count(*) FROM children c WHERE c.teacher_id = t.id AND c.is_active) AS children
                                  FROM teachers t JOIN schools s ON s.id = t.school_id WHERE {' AND '.join(where_t)} ORDER BY s.school_code, t.role DESC, t.phone_hash""", *args_t)
    ids = [t["id"] for t in teachers]
    who = {t["id"]: code_of(t["phone_hash"]) for t in teachers}
    schools = sorted({t["school_code"] for t in teachers})
    print(f"Ankur Saathi pilot, {day.strftime('%A %d %B %Y')} (India time)            read at {now.strftime('%H:%M')} IST")
    print(f"{len(teachers)} accounts in {len(schools)} school(s): {', '.join(schools) or '—'}" + ("   [demo and test accounts INCLUDED]" if include_demo else "   [demo and test accounts left out]"))
    if not ids:
        print("\nNo accounts to report on.")
        return

    # ---- 1. accounts ----------------------------------------------------------------------------------------------------------
    head(1, "Accounts")
    ev = await db.fetch("""SELECT teacher_id, event, count(*) AS n, min(created_at) AS first, max(created_at) AS last FROM auth_events
                           WHERE teacher_id = ANY($1) AND created_at >= $2 AND created_at < $3 GROUP BY teacher_id, event""", ids, start, end)
    by = collections.defaultdict(dict)
    for r in ev:
        by[r["teacher_id"]][r["event"]] = r
    ever = {r["teacher_id"]: r["first"] for r in await db.fetch("SELECT teacher_id, min(created_at) AS first FROM auth_events WHERE teacher_id = ANY($1) AND event = 'login_ok' GROUP BY teacher_id", ids)}
    rows = []
    for t in teachers:
        e = by.get(t["id"], {})
        ok, bad = e.get("login_ok"), e.get("login_failed")
        state = []
        if t["locked_until"] and t["locked_until"] > now:
            state.append("LOCKED")
        if t["must_change_pin"]:
            state.append("temporary password")
        if t["id"] not in ever:
            state.append("never signed in")
        rows.append([who[t["id"]], t["school_code"], "leader" if t["role"] == "school_admin" else "teacher", t["children"],
                     f"{ok['n']} (first {hhmm(ok['first'])}, last {hhmm(ok['last'])})" if ok else "—", bad["n"] if bad else 0, ago(t["last_active_at"], now), ", ".join(state)])
    table(rows, ["Code", "School", "Role", "Children", f"Sign-ins {when}", "Wrong pw", "Last active", "Note"])

    ai_calls = {}
    try:
        from app.services import ai_budget as ab0
        ai_calls = {r["teacher_id"]: r["n"] for r in await db.fetch("SELECT teacher_id, count(*) AS n FROM ai_usage WHERE kind = 'plan' AND created_at >= $1 AND created_at < $2 GROUP BY teacher_id", start, end)}
    except Exception:       # the meter table may be missing on a practice database
        pass

    # ---- 2. plans -------------------------------------------------------------------------------------------------------------
    head(2, f"Plans made {when}")
    plans = await db.fetch("""SELECT p.teacher_id, p.created_at, p.domain_id, p.selected_competency_id, p.generation_time_ms, p.claude_model,
                                     p.plan_content->>'served_from' AS source, p.plan_content->>'session_minutes' AS minutes, p.plan_date,
                                     p.plan_content->'_checks' AS checks
                              FROM daily_plans p WHERE p.teacher_id = ANY($1) AND p.created_at >= $2 AND p.created_at < $3 ORDER BY p.created_at""", ids, start, end)
    rows = [[hhmm(p["created_at"]), who[p["teacher_id"]], p["domain_id"], p["selected_competency_id"], f"{p['minutes'] or '?'} min", p["source"] or "?",
             (f"{p['generation_time_ms'] / 1000:.0f}s" if p["generation_time_ms"] >= 1000 else f"{p['generation_time_ms']} ms") if p["generation_time_ms"] else "—", str(p["plan_date"])] for p in plans]
    table(rows, ["Time", "Teacher", "Subject", "Skill", "Length", "Source", "Took", "For"])
    src = collections.Counter(p["source"] or "?" for p in plans)
    print(f"   {len(plans)} plan(s)" + (": " + ", ".join(f"{k} {v}" for k, v in src.most_common()) if plans else "") + f"   by {len({p['teacher_id'] for p in plans})} teacher(s)")
    for note in replaced_plan_notes(plans, ai_calls, who):
        print("   Note: " + note)
    print("   (One plan is kept per teacher, subject and day: making it again replaces the earlier one, so the Time is when it was first made and the rest is the latest.)")
    print("   (source: ai = written by the AI; library = the quick plan from the block library; library_offline = made on a phone with no signal and sent later; sample = the AI limit was reached)")
    check_lines, check_follow = plan_check_lines(plans, who)
    if plans:
        print("\n   Plan checks (what the code found in these plans; a warning quotes a few words of plan text, never a child):")
        print("\n".join(check_lines))

    # ---- 3. AI ----------------------------------------------------------------------------------------------------------------
    head(3, f"AI use {when}")
    try:
        from app.services import ai_budget as ab
        use = await db.fetch(f"SELECT teacher_id, kind, model, {await ab._sums(db)}, count(*) AS n FROM ai_usage WHERE created_at >= $1 AND created_at < $2 GROUP BY teacher_id, kind, model", start, end)
        total, per_kind, per_t = 0.0, collections.defaultdict(lambda: [0, 0.0]), collections.defaultdict(lambda: [0, 0.0])
        for r in use:
            cost = ab._rows_cost([r])
            total += cost
            per_kind[r["kind"]][0] += r["n"]; per_kind[r["kind"]][1] += cost
            key = r["teacher_id"] if r["teacher_id"] in who else None             # None: an account not in this report (another school, a deleted account)
            per_t[key][0] += r["n"]; per_t[key][1] += cost
        table([[k, n, f"${c:,.2f}"] for k, (n, c) in sorted(per_kind.items())], ["Kind", "Calls", "Cost"])
        table([[who.get(t, "(other accounts)"), n, f"${c:,.2f}"] for t, (n, c) in sorted(per_t.items(), key=lambda x: -x[1][1])], ["Teacher", "Calls", "Cost"])
        print(f"   all accounts {when}: ${total:,.2f} (the meter's estimate; scripts/ai_usage.py status shows the budget)")
    except Exception as e:  # the meter table may be missing on a practice database
        print(f"   (the AI meter could not be read: {e.__class__.__name__})")

    # ---- 4. review ------------------------------------------------------------------------------------------------------------
    head(4, f"Review work {when} (children are counted, never named)")
    evid = await db.fetch("""SELECT teacher_id, channel, status, teacher_pre_judgment, final_decision, child_id, evidence_data->>'marked_by' AS marked_by
                             FROM assessment_evidence WHERE teacher_id = ANY($1) AND created_at >= $2 AND created_at < $3""", ids, start, end)
    per = collections.defaultdict(lambda: {"kids": set(), "photo": 0, "marked": 0, "other": 0, "A": 0, "PA": 0, "NA": 0, "pre": collections.Counter(), "final": collections.Counter()})
    short = {"achieved": "A", "partially_achieved": "PA", "not_achieved": "NA"}
    for r in evid:
        p = per[r["teacher_id"]]
        p["kids"].add(r["child_id"])
        if r["channel"] == "written_photo":
            p["marked" if r["marked_by"] == "teacher" else "photo"] += 1
        else:
            p["other"] += 1
        if r["status"] in short:
            p[short[r["status"]]] += 1
        if r["teacher_pre_judgment"]:
            p["pre"][r["teacher_pre_judgment"]] += 1
        if r["final_decision"]:
            p["final"][r["final_decision"]] += 1
    rows = [[who[t], len(p["kids"]), p["photo"], p["marked"], p["other"], f"{p['A']} / {p['PA']} / {p['NA']}",
             ", ".join(f"{k} {v}" for k, v in p["pre"].items()) or "—", ", ".join(f"{k} {v}" for k, v in p["final"].items()) or "—"]
            for t, p in sorted(per.items(), key=lambda x: who[x[0]])]
    table(rows, ["Teacher", "Children", "By photo", "Marked by her", "Observed / read", "A / PA / NA", "First judgment", "Final decision"])
    batches = await db.fetch("SELECT teacher_id, count(*) AS n FROM review_analyses WHERE teacher_id = ANY($1) AND created_at >= $2 AND created_at < $3 GROUP BY teacher_id", ids, start, end)
    if batches:
        print("   photo batches sent to the AI: " + ", ".join(f"{who[b['teacher_id']]} {b['n']}" for b in batches))
    print("   (By photo = a child's sheet read by the AI; Marked by her = ticked on the screen; Observed / read = observation marks and reading-aloud scores)")

    # ---- 5. class summary -----------------------------------------------------------------------------------------------------
    head(5, f"Class summary: where the children are {when} (per skill, counts only)")
    lv = await db.fetch("""SELECT e.competency_id, c.name_en, e.status, count(DISTINCT e.child_id) AS n FROM assessment_evidence e JOIN competencies c ON c.id = e.competency_id
                           WHERE e.teacher_id = ANY($1) AND e.created_at >= $2 AND e.created_at < $3 GROUP BY e.competency_id, c.name_en, e.status""", ids, start, end)
    sk = collections.defaultdict(lambda: {"name": "", "A": 0, "PA": 0, "NA": 0, "other": 0})
    for r in lv:
        s_ = sk[r["competency_id"]]
        s_["name"] = r["name_en"] or ""
        s_[short.get(r["status"], "other")] += r["n"]
    table([[k, v["name"][:40], v["A"], v["PA"], v["NA"], v["other"]] for k, v in sorted(sk.items())], ["Skill", "Name", "Achieved", "Partly", "Not yet", "Other"])

    # ---- 6. to follow up ------------------------------------------------------------------------------------------------------
    head(6, "To follow up")
    items = []
    for t in teachers:
        c = who[t["id"]]
        if t["id"] not in ever and t["role"] == "teacher":
            items.append(f"{c} ({t['school_code']}) has never signed in.")
        elif t["role"] == "teacher" and (not t["last_active_at"] or (now - t["last_active_at"]).days >= QUIET_DAYS):
            items.append(f"{c} has not used the app for {QUIET_DAYS}+ days (last: {ago(t['last_active_at'], now)}).")
        if t["locked_until"] and t["locked_until"] > now:
            items.append(f"{c} is LOCKED until {hhmm(t['locked_until'])}: the school leader can unlock.")
        e = by.get(t["id"], {})
        if e.get("login_failed") and e["login_failed"]["n"] >= 3:
            items.append(f"{c}: {e['login_failed']['n']} wrong passwords {when}.")
    items.extend(temporary_password_items(teachers, ever, who))
    for p in plans:
        if p["source"] == "sample":
            items.append(f"{who[p['teacher_id']]}: a plan at {hhmm(p['created_at'])} came from the SAMPLE (the AI limit was reached).")
    items.extend(check_follow)
    made = {(p["teacher_id"]) for p in plans}
    for t, p in per.items():
        if p["photo"] + p["marked"] and not await db.fetchval("SELECT 1 FROM daily_plans WHERE teacher_id = $1 AND plan_date = $2 LIMIT 1", t, day):
            items.append(f"{who[t]}: review work recorded but no plan stored for {day}.")
    print("\n".join(f"   - {i}" for i in items) if items else "   Nothing to follow up.")
    print("\n(Counts only: to look at one child or one plan, use the app as that teacher on a test account, never this page.)")


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="the day (YYYY-MM-DD, India time); default today")
    ap.add_argument("--school", help="one school code only")
    ap.add_argument("--include-demo", action="store_true", help="also the demo and test accounts")
    ac.add_db_args(ap)
    args = ap.parse_args()
    load_env(getattr(args, "env_file", None))
    day = date.fromisoformat(args.date) if args.date else datetime.now(IST).date()
    db = await ac.connect(args)
    try:
        await run(db, day, args.school, args.include_demo)
    finally:
        await db.close()


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(main())
