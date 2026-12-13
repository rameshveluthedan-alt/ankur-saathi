#!/usr/bin/env python3
"""
The skill layer in one workbook for the education lead (13 Dec 2026): each part with what it is FOR and how the app uses it, so a change can be judged by its effect.
READ-ONLY: it reads the database (and the app's own group-skill code, so the 'Groups' sheet shows exactly what a plan would use).

    python scripts/export_skill_review_xlsx.py --env-file backend/.env -o C:\\dev\\plan_review\\skill_review.xlsx

Sheets
  Read me               the parts, their purpose, where the app uses them, what a change would do, what to review first
  Groups for each skill  when a teacher picks a skill: what the Beginners and the Proficients do, and whether a reviewed bridge or the default rule decides (101)
  Skills and NIPUN      every skill: wording, how it is checked, Achieved / Partly / Not yet, and the AI-proposed NIPUN Bharat codes (101)
  Prerequisites         every 'comes before' link, hard or soft, and what it is used for (142); 'Missing links' for links we do not have
  Learning outcomes     the finer steps inside some skills (66): not used by the app yet
Requires: pip install openpyxl asyncpg
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "backend")]

from openpyxl import Workbook
from openpyxl.styles import Alignment

import anchor_common as ac
from build_review_pack import f, write_table, add_list
from app.services import group_skills

GRADE = {"balvatika": "Balvatika", "grade_1": "Class 1", "grade_2": "Class 2", "grade_3": "Class 3"}
SUBJECT = {"N": "Maths", "L": "Hindi"}
MODE = {"observed": "observed (✓ देखकर)", "written": "worksheet photo (📸)", "oral_reading": "reading aloud (⏱️)", "photo": "worksheet photo (📸)"}
HARD_USE = ("chooses the Beginners' and Proficients' skill when no reviewed bridge decides; sets what a group may practise on its own; "
            "offers the choices in the group-skill drawer; and is listed for the AI as the foundation chain")
SOFT_USE = "listed for the AI as background only (the I Do can recall it); it never chooses a group's skill"

README = [
    ("Ankur Saathi: the skill layer, for review", True, 14),
    ("Every lesson the app makes starts from this layer: the 101 skills (53 Maths, 48 Hindi, Balvatika to Class 3), the links between them, and how they map to NIPUN Bharat. "
     "Each sheet says what its part is for, so a change can be judged by what it would do in class.", False, 11),
    ("", False, 11),
    ("1. Groups for each skill  (review FIRST: it decides what two of the three groups are taught)", True, 12),
    ("What: when a teacher picks the day's skill, the Progressors learn that skill; the Beginners work one step back and the Proficients one step ahead. This sheet shows, for all 101 skills, "
     "exactly which skill each group gets, as the app computes it today.", False, 11),
    ("How it is decided: a REVIEWED BRIDGE when there is one (62 skills, already approved); otherwise the DEFAULT RULE: the Beginners get the skill's first hard prerequisite, the Proficients "
     "the first skill that builds on it. 'Stays on the skill' means nothing comes before or after it. The teacher can still change a group's skill in the app on any day.", False, 11),
    ("What a change does: the next plan for that skill teaches the group the skill you name, with its own lesson, worksheet and show-me questions.", False, 11),
    ("", False, 11),
    ("2. Prerequisites  ('this skill comes before that one')", True, 12),
    ("Hard link: must come first. It is used to choose a group's skill (where no bridge decides), to decide what a group may safely practise on its own while the teacher teaches "
     "another group, to offer the choices when a teacher changes a group's skill, and it is listed for the AI as the chain of foundations.", False, 11),
    ("Soft link: helps but is not required. It is only listed for the AI as background; it never chooses a group's skill.", False, 11),
    ("What a change does: a wrong hard link can give the Beginners an unrelated skill, or let a group practise alone on something it has not learned. Add links we are missing in 'Missing links'.", False, 11),
    ("", False, 11),
    ("3. Skills and NIPUN", True, 12),
    ("The skill's Hindi name is what teachers see everywhere. 'How it is checked' and the Achieved / Partly / Not yet criteria decide how the teacher records each child (and the worksheet's answer key).", False, 11),
    ("The NIPUN Bharat codes (Annexure I learning outcomes) were PROPOSED BY AI and nobody has confirmed them. Teachers do not see them; they are used in the coverage labels and reports, "
     "and will be used for reports to officers. Please mark each mapping Agree / Change / Not sure, and give the right codes where it is wrong. 'Match': exact, partial, related or loose.", False, 11),
    ("", False, 11),
    ("4. Learning outcomes  (lowest priority)", True, 12),
    ("Finer steps inside some skills (letter recognition: vowels; the first 20 consonants; letter sounds). The app does NOT use them yet. They could later give finer progress "
     "('knows the vowels, not yet the consonants'), sharper placement items, and reports on which part of a skill a child is stuck on. Check that the steps are right and complete.", False, 11),
    ("", False, 11),
    ("How to fill", True, 12),
    ("Green columns are ours (what the app has today); amber columns are yours. Use the drop-downs where there is one; write new wording or a skill code where needed. "
     "Rows about the demo lesson (carry addition, N2.3.1-N3.3.1) are not special: please review all rows. It is fine to leave a row blank if it looks right.", False, 11),
]


def criteria(v):
    d = json.loads(v) if isinstance(v, str) else (v or {})
    g = lambda k: ((d.get(k) or {}).get("description") if isinstance(d.get(k), dict) else d.get(k)) or ""
    return g("achieved"), g("partially_achieved"), g("not_achieved")


async def build(args):
    db = await ac.connect(args)
    try:
        comps = await db.fetch("SELECT * FROM competencies WHERE is_active IS NOT FALSE ORDER BY CASE WHEN id LIKE 'N%' THEN 0 ELSE 1 END, "
                               "CASE grade_level WHEN 'balvatika' THEN 0 WHEN 'grade_1' THEN 1 WHEN 'grade_2' THEN 2 ELSE 3 END, sort_order, id")
        name = {c["id"]: c["name_hi"] for c in comps}
        strand = {}
        if await db.fetchval("SELECT to_regclass('subdomains') IS NOT NULL"):
            cols = {r["column_name"] for r in await db.fetch("SELECT column_name FROM information_schema.columns WHERE table_name = 'subdomains'")}
            nm = "name_en" if "name_en" in cols else ("name" if "name" in cols else None)
            if nm:
                strand = {r["id"]: r[nm] for r in await db.fetch(f"SELECT id, {nm} FROM subdomains")}
        links = await db.fetch("SELECT competency_id, prerequisite_id, prerequisite_type FROM competency_prerequisites ORDER BY competency_id, prerequisite_type, prerequisite_id")
        outcomes = await db.fetch("SELECT * FROM learning_outcomes ORDER BY competency_id, sort_order, id")
        bridges = {}
        if await db.fetchval("SELECT to_regclass('skill_bridges') IS NOT NULL"):
            bridges = {r["skill_id"]: r for r in await db.fetch("SELECT * FROM skill_bridges WHERE approved")}
        groups = []
        for c in comps:
            sid = c["id"]
            b, p = await group_skills.derived_beginner_id(db, sid), await group_skills.derived_proficient_id(db, sid)
            cb_b, cb_p = await group_skills.curated_pick(db, "beginner", sid), await group_skills.curated_pick(db, "proficient", sid)
            how = lambda pick, got, rule: "reviewed bridge" if pick else ("stays on the skill (nothing " + rule + ")" if got == sid else "default rule")
            groups.append(dict(id=sid, subject=SUBJECT.get(sid[0], ""), cls=GRADE.get(c["grade_level"], c["grade_level"]), skill=c["name_hi"],
                               beg=f"{b}: {name.get(b, '')}" if b != sid else "(same skill)", beg_how=how(cb_b, b, "comes before it"),
                               pro=f"{p}: {name.get(p, '')}" if p != sid else "(same skill)", pro_how=how(cb_p, p, "builds on it"),
                               note=(bridges.get(sid) or {}).get("note") or ""))
    finally:
        await db.close()
    rule_beg = {}
    for l in links:                                   # the link the default rule uses for the Beginners: the first hard prerequisite by id
        if l["prerequisite_type"] == "hard":
            rule_beg.setdefault(l["competency_id"], l["prerequisite_id"])

    wb = Workbook()
    rd = wb.active
    rd.title = "Read me"
    for i, (t, b, s) in enumerate(README, 1):
        c = rd.cell(row=i, column=1, value=t)
        c.font = f(bold=b, size=s)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    rd.column_dimensions["A"].width = 150

    ws = wb.create_sheet("Groups for each skill")
    specs = [("id", "Skill", 9), ("subject", "Subject", 8), ("cls", "Class", 9), ("skill", "Skill (as teachers see it)", 34),
             ("beg", "Beginners do", 34), ("beg_how", "Decided by", 16), ("pro", "Proficients do", 34), ("pro_how", "Decided by", 16), ("note", "Bridge note", 34),
             ("r_ok", "Agree?", 10), ("r_beg", "Beginners should do (skill code)", 16), ("r_pro", "Proficients should do (skill code)", 16), ("r_note", "Notes", 34)]
    reviewer = {"r_ok", "r_beg", "r_pro", "r_note"}
    idx, last = write_table(ws, specs, groups, reviewer)
    add_list(ws, idx["r_ok"], 2, last, ["Yes", "Change"], "Agree?", "Yes or Change")
    ws.freeze_panes = "E2"

    ws = wb.create_sheet("Skills and NIPUN")
    rows = []
    for c in comps:
        a, pa, na = criteria(c["apna_criteria"])
        rows.append(dict(id=c["id"], subject=SUBJECT.get(c["id"][0], ""), cls=GRADE.get(c["grade_level"], c["grade_level"]), strand=strand.get(c["subdomain_id"], c["subdomain_id"]),
                         hi=c["name_hi"], en=c["name_en"], desc=c["description_hi"] or c["description_en"] or "", mode=MODE.get(c["assessment_modality"], c["assessment_modality"]),
                         a=a, pa=pa, na=na, codes=", ".join(c["nipun_codes"] or []), match=c["nipun_match"], conf=c["nipun_confidence"], says=c["nipun_says"], nnote=c["nipun_note"],
                         status="AI-proposed" if c["nipun_review_status"] == "ai_proposed" else c["nipun_review_status"]))
    specs = [("id", "Skill", 9), ("subject", "Subject", 8), ("cls", "Class", 9), ("strand", "Strand", 16), ("hi", "Name (Hindi: teachers see this)", 32), ("en", "Name (English)", 30),
             ("desc", "Description", 34), ("mode", "How it is checked", 14), ("a", "Achieved", 28), ("pa", "Partly achieved", 28), ("na", "Not yet", 26),
             ("codes", "NIPUN codes (AI-proposed)", 14), ("match", "Match", 9), ("conf", "Confidence", 10), ("says", "What NIPUN says", 40), ("nnote", "Why this mapping", 30), ("status", "Status", 11),
             ("r_name", "Name / criteria OK?", 11), ("r_nipun", "NIPUN mapping", 12), ("r_codes", "Right NIPUN codes", 14), ("r_note", "Notes", 34)]
    reviewer = {"r_name", "r_nipun", "r_codes", "r_note"}
    idx, last = write_table(ws, specs, rows, reviewer)
    add_list(ws, idx["r_name"], 2, last, ["Yes", "Change"], "Name and criteria", "Yes or Change")
    add_list(ws, idx["r_nipun"], 2, last, ["Agree", "Change", "Not sure"], "NIPUN mapping", "Agree, Change or Not sure")
    ws.freeze_panes = "F2"

    ws = wb.create_sheet("Prerequisites")
    rows = [dict(skill=f"{l['competency_id']}: {name.get(l['competency_id'], '')}", needs=f"{l['prerequisite_id']}: {name.get(l['prerequisite_id'], '')}",
                 typ=l["prerequisite_type"], rule="yes" if rule_beg.get(l["competency_id"]) == l["prerequisite_id"] else "",
                 use=HARD_USE if l["prerequisite_type"] == "hard" else SOFT_USE) for l in links]
    specs = [("skill", "Skill", 40), ("needs", "Comes after (needs first)", 40), ("typ", "Hard / soft", 9), ("rule", "Default Beginners' skill?", 11), ("use", "What this link is used for", 60),
             ("r_ok", "Correct?", 14), ("r_note", "Notes", 34)]
    idx, last = write_table(ws, specs, rows, {"r_ok", "r_note"}, centered=("typ", "rule"))
    add_list(ws, idx["r_ok"], 2, last, ["Yes", "Should be hard", "Should be soft", "Remove"], "Correct?", "Pick one")
    ws.freeze_panes = "C2"

    ws = wb.create_sheet("Missing links")
    specs = [("skill", "Skill (code)", 14), ("needs", "Needs first (code)", 14), ("typ", "Hard / soft", 10), ("why", "Why", 60)]
    idx, last = write_table(ws, specs, [{} for _ in range(30)], {"skill", "needs", "typ", "why"})
    add_list(ws, idx["typ"], 2, last, ["hard", "soft"], "Hard or soft", "hard or soft")

    ws = wb.create_sheet("Learning outcomes")
    rows = [dict(id=o["id"], skill=f"{o['competency_id']}: {name.get(o['competency_id'], '')}", hi=o["name_hi"], en=o["name_en"],
                 mode=MODE.get(o["assessment_modality"], o["assessment_modality"])) for o in outcomes]
    specs = [("id", "Step", 11), ("skill", "Skill", 38), ("hi", "Step (Hindi)", 40), ("en", "Step (English)", 40), ("mode", "How it is checked", 16),
             ("r_ok", "Correct?", 11), ("r_missing", "Missing steps", 34), ("r_note", "Notes", 30)]
    idx, last = write_table(ws, specs, rows, {"r_ok", "r_missing", "r_note"})
    add_list(ws, idx["r_ok"], 2, last, ["Yes", "Change", "Drop"], "Correct?", "Yes, Change or Drop")
    ws.freeze_panes = "C2"

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    from collections import Counter
    print(f"wrote {out}: {len(groups)} skills; groups decided by {dict(Counter(g['beg_how'] for g in groups))} (Beginners), {dict(Counter(g['pro_how'] for g in groups))} (Proficients); "
          f"{len(links)} links ({dict(Counter(l['prerequisite_type'] for l in links))}); {len(outcomes)} learning outcomes")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", required=True)
    ac.add_db_args(ap)
    asyncio.run(build(ap.parse_args()))


if __name__ == "__main__":
    main()
