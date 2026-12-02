"""
Ankur Saathi — real-model batch test.

Runs the SAME pipeline the app uses (retrieval, the model, the automatic repairs, the validator, the worksheet renderer)
for every skill, one after another, and records what happened. The result tells us which skills are safe to show a juror,
and gives the evaluation numbers for the deck.

    python scripts/batch_generate.py --limit 3                      # a first, cheap try on 3 skills
    python scripts/batch_generate.py --domain numeracy               # all 53 numeracy skills
    python scripts/batch_generate.py                                 # all 101 skills (about 2 hours, about $13)
    python scripts/batch_generate.py --only N2.3.2,L2.6.1 --redo     # run named skills again
    python scripts/batch_generate.py --stub --limit 4 --yes          # a dry run with a FAKE model: no key, no cost
    python scripts/batch_generate.py --medium en --only N1.2.3,N2.3.2   # ENGLISH-medium maths plans (the Chennai pilot, Dec 2026)

--medium en sets the test teacher's class to English medium for the run and puts it back afterwards. Only maths skills are run
(Hindi literacy is Hindi for every class); the report is docs/batch/batch_results_en.csv and the plans go to docs/batch/plans_en.
An English plan with Hindi left in it carries the warning 'hindi_left_in_english'. No recorded samples are saved (they are Hindi).

It uses backend/.env (your ANTHROPIC_API_KEY and DATABASE_URL), so it spends YOUR credits. It asks before it starts,
stops when the estimated spend reaches --max-cost, and can be interrupted and resumed: skills already recorded as ok are skipped.
Plans are written under far-future dates so they never touch your real plans, and are deleted afterwards (--keep-plans keeps them).

Output: docs/batch/batch_results.csv (one row per skill). Then run: python scripts/build_coverage.py
"""

import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):          # a pipe on Windows uses a legacy code page that cannot print Hindi
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

import argparse
import asyncio
import contextlib
import csv
import shutil
import io
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
DEMO_TEACHER = "10000001-aaaa-bbbb-cccc-000000000001"
FIELDS = ["competency_id", "domain", "grade", "status", "error", "seconds", "input_tokens", "output_tokens",
          "repair_input_tokens", "repair_output_tokens", "est_cost_usd", "warnings_after", "warnings", "stick_repairs",
          "worksheet_repairs", "style_changes", "anchor_id", "anchor_match", "passage_match", "render_ok", "generated_at",
          "cfu_written", "cfu_kept", "cfu_dropped", "cfu_topup"]
# the order version v27i wrote (the CFU columns in the MIDDLE): rows written that way are repaired by migrate_csv
FIELDS_V27I = ["competency_id", "domain", "grade", "status", "error", "seconds", "input_tokens", "output_tokens",
          "repair_input_tokens", "repair_output_tokens", "est_cost_usd", "warnings_after", "warnings", "stick_repairs",
          "worksheet_repairs", "style_changes", "cfu_written", "cfu_kept", "cfu_dropped", "anchor_id", "anchor_match",
          "passage_match", "render_ok", "generated_at"]


def domain_of(cid: str) -> str:
    return "numeracy" if cid.startswith("N") else "r1_literacy"


def plans_dir(args) -> Path:
    """Where each plan is written as it is: English-medium plans apart from the Hindi ones."""
    return ROOT / "docs" / "batch" / ("plans_en" if getattr(args, "medium", "hi") == "en" else "plans")


def english_settings(args) -> str:
    """For --medium en: only maths, its own report file, no recorded samples. Returns an error message, or ''."""
    if args.medium != "en":
        return ""
    if args.domain == "r1_literacy" or (args.only and any(not x.strip().startswith("N") for x in args.only.split(","))):
        return "--medium en runs maths skills only: Hindi literacy is Hindi for every class."
    if args.save_samples:
        return "--medium en saves no recorded samples (the recorded plans are Hindi)."
    args.domain = "numeracy"
    if args.out is None:
        args.out = str(ROOT / "docs" / "batch" / "batch_results_en.csv")
    return ""


# ── a fake model for dry runs ───────────────────────────────────────────────

def stub_plan(domain: str, prompt: str) -> dict:
    anchor = {k: "x" for k in ("narration_hi", "opening_question_hi", "closing_question_hi",
                               "beginner_participation_hi", "progressor_participation_hi", "proficient_participation_hi")}
    titles = re.findall(r'"([^"]+)" \((RP-\d+)\)', prompt.split("INDEPENDENT-PRACTICE PASSAGES")[-1]) if "INDEPENDENT-PRACTICE PASSAGES" in prompt else []
    others = " ".join(f"{t[0]} ({t[1]})" for t in titles)
    blocks = [{"type": "teach", "duration_minutes": 22, "teach_group": g, "other_groups_hi": others,
               "talking_points": {"i_do_hi": "पढ़कर दिखाएँ", "we_do_hi": "साथ में करें", "you_do_hi": "खुद करें"}} for g in ("beginner", "progressor", "proficient")]
    if domain == "numeracy":
        pairs = [(21, 14), (32, 15), (23, 16), (54, 23), (35, 12), (61, 28), (72, 17), (46, 33)]
        pr = [(a, b) for a, b in [(36, 27), (48, 35), (54, 26), (19, 43), (67, 28), (29, 17), (25, 38), (15, 47)]]
        pf = [(192, 641), (356, 287), (129, 463), (475, 238), (367, 156), (284, 419), (258, 367), (435, 289)]
        mk = lambda lst: [{"number": i, "problem_hi": f"{a} + {b}", "answer": str(a + b)} for i, (a, b) in enumerate(lst, 1)]
        ws = {"beginner": {"problems": mk(pairs), "required_count": 5}, "progressor": {"problems": mk(pr), "required_count": 6},
              "proficient": {"problems": mk(pf), "required_count": 8}}
    else:
        q = lambda n, t: {"number": n, "problem_hi": t, "answer": "उत्तर", "row_type": None, "answer_type": "lines"}
        sheet = lambda: {"instructions_hi": "पढ़ो", "required_count": 3, "passage_block": {"title": "x", "text": "y"},
                         "problems": [q(1, "पहला सवाल क्या है?"), q(2, "दूसरा सवाल क्या है?"), q(3, "तीसरा सवाल क्या है?")]}
        ws = {"beginner": {"instructions_hi": "सुनो", "required_count": 1, "problems": [q(1, "कौन था?")], "example_block": {"problem_hi": "क"}},
              "progressor": sheet(), "proficient": sheet()}
    return {"anchor": anchor, "prep_hi": ["चार्ट पेपर"], "rotation_schedule": {"blocks": blocks}, "worksheets": ws,
            "explainability": {"items": [{"title_hi": "t", "title_en": "t", "body_hi": "b", "body_en": "b"}]}}


def install_stub(plan_service):
    class FM:
        async def create(self, **kw):
            prompt = kw["messages"][0]["content"]
            domain = "r1_literacy" if "FIXED READING PASSAGES" in prompt else "numeracy"
            plan = stub_plan(domain, prompt)
            from app.services import plan_language
            if plan_language.is_english():                       # an English-medium plan: the fake model writes English too
                walk = lambda o: ({k: walk(v) for k, v in o.items()} if isinstance(o, dict) else [walk(v) for v in o] if isinstance(o, list)
                                  else ("Do it together" if isinstance(o, str) and re.search(r"[ऀ-ॿ]", o) else o))
                plan = walk(plan)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(plan, ensure_ascii=False))],
                                   stop_reason="end_turn", usage="Usage(input_tokens=9000, output_tokens=9500)")
    class FC:
        def __init__(self, **kw): self.messages = FM()
    plan_service.anthropic.AsyncAnthropic = FC


# ── one skill ───────────────────────────────────────────────────────────────

def migrate_csv(path: Path) -> None:
    """Bring an existing report file up to the current columns, and repair rows written by v27i (new CFU columns in the MIDDLE, under an older header, so every cell after them
    was under the wrong name). Old rows get empty CFU cells. The original is kept as <name>.bak. A file that is already current is not touched."""
    if not path.exists():
        return
    with path.open(encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.reader(fh) if r]
    if not rows:
        return
    header, body = rows[0], rows[1:]
    if header == FIELDS and all(len(r) == len(FIELDS) for r in body):
        return
    fixed, repaired = [], 0
    for r in body:
        if len(r) == len(header):
            d = dict(zip(header, r))
        elif len(r) == len(FIELDS_V27I):                          # a row v27i appended under an older header: its own order says what each cell is
            d, repaired = dict(zip(FIELDS_V27I, r)), repaired + 1
        else:
            d = dict(zip(header, r))                              # anything else: keep what lines up, drop stray cells
        fixed.append({k: d.get(k, "") for k in FIELDS})
    backup = path.with_name(path.name + ".bak")
    if not backup.exists():
        shutil.copy2(path, backup)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(fixed)
    tmp.replace(path)
    print(f"Updated {path.name} to the current columns: {len(fixed)} rows kept" + (f", {repaired} repaired" if repaired else "") + f" (the original is saved as {backup.name}).")


def show_cfu(cid: str, plan: dict) -> None:
    """Print the check-for-understanding questions of one plan, to read (and for Vaishnavi to review)."""
    print(f"\n  ── CFU for {cid} ──")
    for b in (plan.get("rotation_schedule") or {}).get("blocks") or []:
        if b.get("type") != "teach":
            continue
        tag = "grounded in recorded mistakes" if b.get("cfu_grounded") else "NO recorded mistakes for this skill"
        print(f"   {b.get('teach_group'):<11} ({tag}): {len(b.get('cfu') or [])} question(s)")
        for n, q in enumerate(b.get("cfu") or [], 1):
            print(f"     {n}. [{q.get('kind')}] {q.get('question_hi')}\n        right: {q.get('expected_hi')}")
            for l in q.get("listen_for") or []:
                print(f"        listen for {l.get('wrong_answer_hi')!r} -> {l.get('misconception_id')} {l.get('misconception_name_hi')}")
            if q.get("shows_hi"):
                print(f"        a right answer shows: {q['shows_hi']}")
    print()


async def run_one(database, plan_service, worksheet_service, fetch_anchor_activity, comp, plan_date, teacher_id, args) -> dict:
    cid, grade, domain = comp["id"], comp["grade_level"], domain_of(comp["id"])
    row = {k: "" for k in FIELDS}
    row.update(competency_id=cid, domain=domain, grade=grade, generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    buf, t0 = io.StringIO(), time.time()
    async with database.get_db() as db:
        try:
            with contextlib.redirect_stdout(buf):
                res = await plan_service.generate_dainik_yojana(db, teacher_id, cid, domain, plan_date, session_minutes=getattr(args, "minutes", None))
            row["status"] = "ok"
            warns = list(res.get("validation_warnings") or [])
        except Exception as e:                                    # a failed skill is a result, not a crash
            row["status"], row["error"], warns = "error", f"{type(e).__name__}: {e}"[:300], []
        row["seconds"] = round(time.time() - t0, 1)
        out = buf.getvalue()
        main_in = main_out = rep_in = rep_out = 0
        for line in out.splitlines():
            m = re.search(r"input_tokens=(\d+), output_tokens=(\d+)", line)
            if not m:
                continue
            if line.strip().startswith("Stick repair call"):
                rep_in += int(m.group(1)); rep_out += int(m.group(2))
            elif line.strip().startswith("Claude:"):
                main_in += int(m.group(1)); main_out += int(m.group(2))
        row.update(input_tokens=main_in, output_tokens=main_out, repair_input_tokens=rep_in, repair_output_tokens=rep_out,
                   est_cost_usd=round((main_in + rep_in) * args.price_in / 1e6 + (main_out + rep_out) * args.price_out / 1e6, 4),
                   warnings_after=len(warns), warnings=" | ".join(w[:140] for w in warns),
                   stick_repairs=sum(1 for l in out.splitlines() if l.strip().startswith("Stick repair:") and ("rewritten" in l or "replaced in code" in l)),
                   worksheet_repairs=sum(1 for l in out.splitlines() if l.strip().startswith("Worksheet repair:") and "NOTE" not in l),
                   # how many wording changes the Hindi style safety net had to make: near 0 means the model followed the prompt (docs/HINDI_STYLE.md)
                   style_changes=sum(int(m.group(1)) for m in (re.match(r"Hindi style: (\d+) wording changes", l.strip()) for l in out.splitlines()) if m))
        # check for understanding (docs/CFU.md): how many questions the model wrote, how many the code let through, and why the rest were dropped
        stats = ((res.get("plan") or {}).get("cfu_stats") or {}) if row["status"] == "ok" else {}
        row.update(cfu_written=sum(x.get("written", 0) for x in stats.values()), cfu_kept=sum(x.get("kept", 0) for x in stats.values()),
                   cfu_dropped=" | ".join(l.strip()[4:].strip()[:300] for l in out.splitlines() if l.strip().startswith("CFU:") and ("dropped" in l or "no CFU" in l or "only" in l)))
        row["cfu_topup"] = ",".join(g for g, x in stats.items() if x.get("topped_up"))          # which groups needed the extra call
        if args.show_cfu and row["status"] == "ok":
            show_cfu(cid, res.get("plan") or {})
        # what the knowledge base offered for this skill
        a = await fetch_anchor_activity(db, domain, grade, cid)
        row["anchor_id"], row["anchor_match"] = (a.id, a.match_quality) if a else ("", "none")
        if domain == "r1_literacy":
            gp = await plan_service.retrieve_group_passages(db, domain, {"progressor": cid}, plan_date)
            row["passage_match"] = (gp.get("progressor") or {}).get("match", "none")
        else:
            row["passage_match"] = "n/a"
        # can the three worksheets be rendered from the stored plan?
        row["render_ok"] = "no"
        if row["status"] == "ok":
            try:
                stored = await db.fetchrow("SELECT plan_content, groups_snapshot FROM daily_plans WHERE teacher_id=$1 AND plan_date=$2 AND domain_id=$3",
                                           teacher_id, plan_date, domain)
                plan_data = stored["plan_content"] if isinstance(stored["plan_content"], dict) else json.loads(stored["plan_content"])
                snap = stored["groups_snapshot"]; snap = json.loads(snap) if isinstance(snap, str) else (snap or {})
                from app.services import ai_budget as _recorded          # imported here: this function can run before main() has imported anything
                # EVERY plan is written out as it is, with its warnings, before anything else: a plan that was paid for must never be lost because it was not kept as a sample (found 25 Oct: two runs, $0.87, nothing left)
                raw_dir = plans_dir(args); raw_dir.mkdir(parents=True, exist_ok=True)
                (raw_dir / ".gitignore").write_text("*\n", encoding="utf-8")                       # scratch: never committed
                (raw_dir / f"{cid}.json").write_text(json.dumps(_recorded.raw_plan_record({k: v for k, v in plan_data.items() if k != "served_from"}, warns, stub=args.stub), ensure_ascii=False, indent=1), encoding="utf-8")
                # only plans from the real model are kept as samples, and by default only CLEAN ones; --accept-warnings keeps a plan WITH its warnings written inside, to be reviewed by a person
                if _recorded.should_keep_sample(save_samples=getattr(args, "save_samples", False), stub=args.stub, served_from=plan_data.get("served_from"), warnings=warns, accept_warnings=getattr(args, "accept_warnings", False)):
                    sample = _recorded.mark_for_review({k: v for k, v in plan_data.items() if k != "served_from"}, warns)
                    if warns:
                        print(f"     {cid}: saved WITH {len(warns)} warning(s): have it read (python scripts\\review_sample_plans.py sheet {cid}), then sign it (... sign {cid} --by \"Name\")")
                    out = ROOT / "db" / "seeds" / "sample_plans"; out.mkdir(parents=True, exist_ok=True)
                    (out / f"{cid}.json").write_text(json.dumps(sample, ensure_ascii=False, indent=1), encoding="utf-8")
                    row["error"] = row["error"] or ""
                ok = True
                for level in ("beginner", "progressor", "proficient"):
                    target = (snap.get(level) or {}).get("target") or cid
                    c = await db.fetchrow("SELECT name_hi, name_en FROM competencies WHERE id=$1", target)
                    html = worksheet_service.render_worksheet(plan_data=plan_data, level=level, competency_id=target,
                                                              competency_name_hi=c["name_hi"] if c else target,
                                                              competency_name_en=c["name_en"] if c else "", domain_id=domain, plan_date=str(plan_date))
                    ok = ok and len(html) > 2000
                row["render_ok"] = "yes" if ok else "no"
            except Exception as e:
                row["render_ok"] = "no"
                row["error"] = (row["error"] + f" render: {type(e).__name__}: {e}")[:300]
    return row


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="comma-separated skill ids")
    ap.add_argument("--domain", choices=["numeracy", "r1_literacy"], help="only this subject")
    ap.add_argument("--limit", type=int, help="only the first N skills (after the other filters)")
    ap.add_argument("--redo", action="store_true", help="run skills again even if already recorded as ok")
    ap.add_argument("--max-cost", type=float, default=25.0, help="stop when the estimated spend reaches this many USD (default 25)")
    ap.add_argument("--price-in", type=float, default=None, help="USD per million input tokens (default: AI_PRICE_INPUT_PER_MTOK from the settings)")
    ap.add_argument("--price-out", type=float, default=None, help="USD per million output tokens (default: AI_PRICE_OUTPUT_PER_MTOK from the settings)")
    ap.add_argument("--save-samples", action="store_true", help="save each clean plan to db/seeds/sample_plans/ (the recorded plans served when the AI limit is reached)")
    ap.add_argument("--accept-warnings", action="store_true", help="with --save-samples: also keep a plan that has warnings, with the warnings written inside the file and _reviewed_by empty until a person has read it (the gate refuses to pass until it is filled)")
    ap.add_argument("--medium", choices=["hi", "en"], default="hi", help="the class's medium for the run: en = English-medium maths plans (the teacher's own setting is put back afterwards)")
    ap.add_argument("--minutes", type=int, choices=[45, 60, 90], default=None, help="the session length of every plan (default: the test teacher's own setting)")
    ap.add_argument("--out", default=None, help="the report file (default docs/batch/batch_results.csv; with --medium en, batch_results_en.csv)")
    ap.add_argument("--teacher-id", default=DEMO_TEACHER)
    ap.add_argument("--start-date", default="2031-01-01", help="first scratch plan date (far in the future, so real plans are never touched)")
    ap.add_argument("--upgrade-csv", action="store_true", help="only bring the report file up to date with the current columns (a backup is kept), then stop: no plans are generated, nothing is spent")
    ap.add_argument("--show-cfu", action="store_true", help="print the check-for-understanding questions of every plan (to read them, or to give Vaishnavi to review)")
    ap.add_argument("--keep-plans", action="store_true", help="keep the generated plans in the database")
    ap.add_argument("--stub", action="store_true", help="use a FAKE model: a dry run that costs nothing and needs no key")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    ap.add_argument("--database-url", help="override DATABASE_URL")
    args = ap.parse_args()
    problem = english_settings(args)
    if problem:
        sys.exit(problem)
    if args.out is None:
        args.out = str(ROOT / "docs" / "batch" / "batch_results.csv")
    if args.upgrade_csv:
        migrate_csv(Path(args.out))
        return

    os.chdir(BACKEND)                                           # the app reads backend/.env from here
    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url
    if args.stub:
        os.environ.setdefault("ANTHROPIC_API_KEY", "stub")
    sys.path[:0] = [str(BACKEND), str(ROOT / "prompts")]
    from app.core import database
    from app.core.config import get_settings
    from app.services import plan_service, worksheet_service
    from orchestrate import fetch_anchor_activity
    if not args.stub and not get_settings().anthropic_api_key:
        sys.exit("ANTHROPIC_API_KEY is not set in backend/.env. Use --stub for a dry run.")
    if args.stub:
        install_stub(plan_service)
    from app.services import ai_budget
    ai_budget.operator_mode()          # the team's own batch: no daily caps, but the total budget and the evaluator reserve still apply
    if args.price_in is None:
        args.price_in = get_settings().ai_price_input_per_mtok
    if args.price_out is None:
        args.price_out = get_settings().ai_price_output_per_mtok

    await database.create_pool()
    async with database.get_db() as db:
        comps = [dict(r) for r in await db.fetch("SELECT id, grade_level FROM competencies WHERE is_active ORDER BY (id LIKE 'L%'), grade_level, sort_order, id")]
    if args.only:
        want = {x.strip() for x in args.only.split(",")}
        comps = [c for c in comps if c["id"] in want]
    if args.domain:
        comps = [c for c in comps if domain_of(c["id"]) == args.domain]
    out_path = Path(args.out)
    migrate_csv(out_path)                                    # an older report file is brought up to date first (with a backup)
    done = set()
    if out_path.exists() and not args.redo:
        done = {r["competency_id"] for r in csv.DictReader(out_path.open(encoding="utf-8")) if r["status"] == "ok"}
    todo = [c for c in comps if c["id"] not in done]
    if args.limit:
        todo = todo[:args.limit]
    if not todo:
        print("Nothing to do: every selected skill is already recorded as ok (use --redo to run again).")
        await database.close_pool()
        return
    est = len(todo) * 0.13
    print(f"{len(todo)} skill(s) to run ({len(comps) - len(todo)} skipped). Model: {'FAKE (stub)' if args.stub else get_settings().claude_model}.")
    print(f"Every plan is also written, as it is, to {plans_dir(args)} (git ignores that folder).")
    if args.save_samples and not args.accept_warnings:
        print("Note: --save-samples keeps a plan as a recorded sample only if it has NO warnings. Add --accept-warnings to keep plans with warnings for a person to review.")
    print(f"Estimated cost {'$0 (stub)' if args.stub else f'about ${est:.0f} (12 to 14 cents each)'}; about {len(todo) * (0 if args.stub else 70) / 3600:.1f} hours; results go to {out_path}")
    if not args.yes and not args.stub:
        if input("This spends your Anthropic credits. Type yes to start: ").strip().lower() != "yes":
            sys.exit("Cancelled. Nothing was run.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not out_path.exists()
    start = date.fromisoformat(args.start_date)
    spent, ok_n, rows = 0.0, 0, []
    from app.services import class_medium
    async with database.get_db() as db:
        medium_before = await class_medium.get(db, args.teacher_id)
        if args.medium != medium_before:
            await class_medium.set_medium(db, args.teacher_id, args.medium)
            print(f"The test teacher's class is {args.medium} medium for this run (it was {medium_before}; put back at the end).")
    try:
        with out_path.open("a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            if new_file:
                w.writeheader()
            for i, comp in enumerate(todo):
                if spent >= args.max_cost:
                    print(f"Stopped: the estimated spend ${spent:.2f} reached --max-cost ${args.max_cost:.2f}. Run again to resume.")
                    break
                row = await run_one(database, plan_service, worksheet_service, fetch_anchor_activity, comp, start + timedelta(days=i), args.teacher_id, args)
                w.writerow(row); fh.flush()
                rows.append(row); spent += float(row["est_cost_usd"] or 0)
                flag = "ok " if row["status"] == "ok" and not row["warnings_after"] and row["render_ok"] == "yes" else "!! "
                print(f"  {flag}{row['competency_id']:<8} {row['seconds']:>6}s  ${row['est_cost_usd']}  warnings={row['warnings_after']}  repairs={row['stick_repairs']}+{row['worksheet_repairs']}  anchor={row['anchor_match']}  {row['error'][:60]}")
                ok_n += row["status"] == "ok"
    finally:
        if args.medium != medium_before:                         # the teacher's own setting back, even after an error or Ctrl+C
            async with database.get_db() as db:
                await class_medium.set_medium(db, args.teacher_id, medium_before)
            print(f"The test teacher's class is back to {medium_before} medium.")
    if not args.keep_plans:
        async with database.get_db() as db:
            n = await db.fetchval("WITH d AS (DELETE FROM daily_plans WHERE teacher_id=$1 AND plan_date >= $2 AND plan_date < $3 RETURNING 1) SELECT count(*) FROM d",
                                  args.teacher_id, start, start + timedelta(days=len(todo) + 1))
        print(f"Removed {n} scratch plans from the database.")
    print(f"The plans themselves are in {plans_dir(args)}. To keep one as a recorded sample: copy <skill>.json to db/seeds/sample_plans/, have it read (python scripts/review_sample_plans.py sheet <skill>) and sign it (python scripts/review_sample_plans.py sign <skill> --by \"Name\").")
    await database.close_pool()
    clean = sum(1 for r in rows if r["status"] == "ok" and not r["warnings_after"] and r["render_ok"] == "yes")
    print(f"\nDone: {len(rows)} run, {ok_n} generated, {clean} fully clean (no warnings, worksheets render), estimated spend ${spent:.2f}.")
    bad = [r for r in rows if not (r["status"] == "ok" and not r["warnings_after"] and r["render_ok"] == "yes")]
    for r in bad:
        print(f"  needs a look: {r['competency_id']}: {r['error'] or r['warnings'][:140] or 'worksheets did not render'}")
    print("Next: python scripts/build_coverage.py")


if __name__ == "__main__":
    asyncio.run(main())
