#!/usr/bin/env python3
"""
Do the children have a recorded level? (READ-ONLY; counts only, never names or roll numbers.)

  .\\scripts\\pilot_report.ps1 -Script class_levels.py [-ScriptArgs "--school","PILOT-01-PFA"] [-IncludeDemo]

For each account: children registered, and per subject how many have a level (beginner / progressor / proficient), where the level came from, and when it was last set.
A child with no level in a subject is in no group of that subject's plan (see docs/AI_BUDGET.md is unrelated; see plan_service.derive_groups_from_positions).
"""

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import anchor_common as ac
from pilot_daily import code_of


async def run(db, school, include_demo):
    where, params = ["TRUE"], []
    if not include_demo:
        where.append("NOT t.is_demo")
    if school:
        params.append(school)
        where.append(f"s.school_code = ${len(params)}")
    teachers = await db.fetch(f"""SELECT t.id, t.phone_hash, t.role, s.school_code, t.enrolled_grades FROM teachers t JOIN schools s ON s.id = t.school_id
                                  WHERE {' AND '.join(where)} ORDER BY s.school_code, t.role DESC, t.phone_hash""", *params)
    for t in teachers:
        kids = await db.fetchval("SELECT count(*) FROM children WHERE teacher_id = $1 AND is_active", t["id"])
        grades = await db.fetch("SELECT enrolled_grade, count(*) AS n FROM children WHERE teacher_id = $1 AND is_active GROUP BY enrolled_grade ORDER BY 1", t["id"])
        print(f"\n{code_of(t['phone_hash'])} ({t['school_code']}, {t['role']}): {kids} children   grades: " + (", ".join(f"{g['enrolled_grade']} {g['n']}" for g in grades) or "-"))
        for dom in ("numeracy", "r1_literacy"):
            rows = await db.fetch("""SELECT clp.bpp_level, clp.source, count(*) AS n, min(clp.current_competency_id) AS lo, max(clp.current_competency_id) AS hi, max(clp.last_assessed) AS last
                                     FROM child_lakshya_positions clp JOIN children c ON c.id = clp.child_id
                                     WHERE c.teacher_id = $1 AND c.is_active AND clp.domain_id = $2 GROUP BY clp.bpp_level, clp.source ORDER BY 1, 2""", t["id"], dom)
            have = sum(r["n"] for r in rows)
            print(f"   {dom}: {have} of {kids} have a level" + ("" if rows else "  (none: every group in the plan is empty)"))
            for r in rows:
                print(f"      {r['bpp_level']:<11} {r['n']:>3}  from {r['source']:<18} skills {r['lo']}..{r['hi']}  last set {r['last']:%d %b %H:%M}" if r["last"] else f"      {r['bpp_level']:<11} {r['n']:>3}  from {r['source']}")
        ev = await db.fetchval("SELECT count(*) FROM assessment_evidence WHERE teacher_id = $1", t["id"])
        print(f"   review results recorded in all: {ev}")


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--school")
    ap.add_argument("--include-demo", action="store_true")
    ac.add_db_args(ap)
    args = ap.parse_args()
    db = await ac.connect(args)
    try:
        await run(db, args.school, args.include_demo)
    finally:
        await db.close()


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(main())
