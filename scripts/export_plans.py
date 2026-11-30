#!/usr/bin/env python3
"""
Export stored plans for review (READ-ONLY: it only selects; no AI is called).

  .\\scripts\\pilot_report.ps1 -Script export_plans.py -ScriptArgs "--skills","N1.2.3,N0.2.4,N1.2.4","--out-dir","C:\\dev\\plan_review"

Writes plans.json (everything) and plans.html (one page to read, print or save as PDF) into --out-dir.
Privacy: only the plan text is exported. Children appear as COUNTS per group (never roll numbers or names); teachers appear by employee code.
The plan's own text can still mention an activity or a number, so keep the folder private.

Options: --skills (comma list; matches the plan's target skill or any group's target), --since YYYY-MM-DD, --school CODE, --include-demo.
Requires: pip install asyncpg
"""

import argparse
import asyncio
import html
import json
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(__file__))
import anchor_common as ac
from pilot_daily import code_of


def esc(x):
    return html.escape(str(x))


def render(x, depth=0, key=""):
    """Any JSON value as nested, readable HTML (the plan's shape varies by skill, so this does not assume field names)."""
    if x is None or x == "" or x == [] or x == {}:
        return ""
    if isinstance(x, dict):
        rows = "".join(f"<div class='k'><span class='kn'>{esc(k)}</span>{render(v, depth + 1, k)}</div>" for k, v in x.items() if render(v, depth + 1, k))
        return f"<div class='o'>{rows}</div>"
    if isinstance(x, list):
        if all(not isinstance(i, (dict, list)) for i in x):
            return "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in x) + "</ul>"
        return "".join(f"<div class='item'><span class='idx'>{n}</span>{render(i, depth + 1)}</div>" for n, i in enumerate(x, 1))
    return f"<span class='v'>{esc(x)}</span>"


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Plans for review</title>
<style>
body{font:14px/1.5 system-ui,Segoe UI,Arial,sans-serif;max-width:980px;margin:24px auto;padding:0 16px;color:#1b1b1b}
h1{font-size:22px} h2{font-size:18px;margin:34px 0 4px;border-top:3px solid #333;padding-top:12px} h3{font-size:15px;margin:18px 0 4px;color:#134}
.meta{color:#555;margin-bottom:8px} .o{margin-left:14px;border-left:2px solid #e3e3e3;padding-left:10px}
.k{margin:3px 0} .kn{display:inline-block;min-width:0;margin-right:8px;font-size:12px;color:#7a4b00;background:#fff3dd;border-radius:3px;padding:0 5px}
.item{margin:6px 0;padding:4px 8px;background:#fafafa;border-radius:4px} .idx{font-size:11px;color:#888;margin-right:6px}
ul{margin:2px 0 2px 18px;padding:0} .v{white-space:pre-wrap} .note{background:#eef6ff;padding:8px 12px;border-radius:6px}
@media print{h2{page-break-before:always} h2:first-of-type{page-break-before:avoid}}
</style></head><body>
<h1>Plans for review</h1>
<p class="note">%(note)s</p>
%(body)s
</body></html>"""


async def run(db, skills, since, school, include_demo, out_dir):
    where, params = ["TRUE"], []
    if skills:
        params.append(skills)
        where.append(f"(p.selected_competency_id = ANY(${len(params)}) OR p.groups_snapshot->'beginner'->>'target' = ANY(${len(params)}) OR p.groups_snapshot->'proficient'->>'target' = ANY(${len(params)}))")
    if since:
        params.append(since)
        where.append(f"p.plan_date >= ${len(params)}")
    if school:
        params.append(school)
        where.append(f"s.school_code = ${len(params)}")
    if not include_demo:
        where.append("NOT t.is_demo")
    rows = await db.fetch(f"""SELECT t.phone_hash, s.school_code, p.plan_date, p.created_at, p.domain_id, p.selected_competency_id,
                                    p.plan_content, p.groups_snapshot, p.claude_model, p.generation_time_ms
                             FROM daily_plans p JOIN teachers t ON t.id = p.teacher_id JOIN schools s ON s.id = t.school_id
                             WHERE {' AND '.join(where)} ORDER BY p.selected_competency_id, p.created_at""", *params)
    names = {r["id"]: r["name_en"] for r in await db.fetch("SELECT id, name_en FROM competencies")}
    out, parts = [], []
    for r in rows:
        content = r["plan_content"] if isinstance(r["plan_content"], dict) else json.loads(r["plan_content"])
        snap = r["groups_snapshot"] if isinstance(r["groups_snapshot"], dict) else json.loads(r["groups_snapshot"])
        groups = {g: {"children": v.get("count"), "target": v.get("target"), "target_name": names.get(v.get("target"))} for g, v in snap.items()}   # counts only: no roll numbers
        rec = {"teacher": code_of(r["phone_hash"]), "school": r["school_code"], "plan_date": str(r["plan_date"]), "made_at": r["created_at"].isoformat(), "subject": r["domain_id"],
               "skill": r["selected_competency_id"], "skill_name": names.get(r["selected_competency_id"]), "model": r["claude_model"],
               "seconds": round((r["generation_time_ms"] or 0) / 1000), "groups": groups, "plan": content}
        out.append(rec)
        gtxt = "; ".join(f"{g}: {v['children']} children, target {v['target']} ({v['target_name']})" for g, v in groups.items())
        parts.append(f"<h2>{esc(rec['skill'])} &middot; {esc(rec['skill_name'])}</h2>"
                     f"<div class='meta'>Teacher {esc(rec['teacher'])} ({esc(rec['school'])}) &middot; plan for {esc(rec['plan_date'])} &middot; {esc(content.get('session_minutes'))} min &middot; "
                     f"source: {esc(content.get('served_from'))} &middot; model {esc(rec['model'])} &middot; {rec['seconds']}s</div>"
                     f"<div class='meta'>Groups: {esc(gtxt)}</div>"
                     f"<h3>The plan</h3>{render(content)}")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "plans.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    note = f"{len(out)} stored plan(s) exported on {date.today()}. Children are counted, never named. Keep this file private."
    with open(os.path.join(out_dir, "plans.html"), "w", encoding="utf-8") as f:
        f.write(PAGE % {"note": esc(note), "body": "".join(parts) or "<p>No plans matched.</p>"})
    print(f"{len(out)} plan(s) written to {out_dir}\\plans.html and plans.json")
    for r in out:
        print(f"  {r['skill']:<8} {r['teacher']}  {r['plan_date']}  {r['plan'].get('session_minutes')} min  {r['plan'].get('served_from')}")


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skills", help="comma list of skill ids, e.g. N1.2.3,N0.2.4")
    ap.add_argument("--since", help="plans for this day or later (YYYY-MM-DD)")
    ap.add_argument("--school")
    ap.add_argument("--include-demo", action="store_true")
    ap.add_argument("--out-dir", required=True)
    ac.add_db_args(ap)
    args = ap.parse_args()
    skills = [s.strip() for s in args.skills.split(",") if s.strip()] if args.skills else []
    since = date.fromisoformat(args.since) if args.since else None
    db = await ac.connect(args)
    try:
        await run(db, skills, since, args.school, args.include_demo, args.out_dir)
    finally:
        await db.close()


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(main())
