#!/usr/bin/env python3
"""
The anchor activities in one Excel workbook, for the education lead to review (30 Nov 2026). READ-ONLY: it reads the database and the block library's files.

    python scripts/export_anchors_xlsx.py --env-file backend/.env -o C:\\dev\\plan_review\\anchors_review.xlsx [--proposal Ankur_Saathi_Unified_Anchors.xlsx]

The proposed bank (BANK below, 30 Nov) is 28 quick-plan settings (12 Maths, 16 Hindi) and 5 hands-on AI templates. It was proposed by an AI review and
checked against the library: every skill has 2 or more quick-plan settings, and every lesson day (the three groups' skills) has a setting with a task for all three.
--proposal: the AI review's workbook ("All 64 Triage" sheet): its verdict and fix note per anchor are shown as PROPOSED, never as the reviewer's.

Sheets
  Read me          what is in it, the findings to look at first, how to fill the review columns
  Bank (33)        the proposed bank in full: board drawing, story, questions, materials, every group task, the colour check, the proposal, the reviewer's columns
  Skill coverage   all skills: how many quick-plan settings of the bank have a task for it, whether its lesson day has one setting for all three groups, the AI match today
  Quick-plan tasks every skill's task in every setting (in the bank or not)
  Archived         the settings and AI templates the proposal retires, with the reason
  AI anchors (14)  today's AI templates in full, for reference
Requires: pip install openpyxl asyncpg
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

import argparse
import asyncio
import collections
import datetime
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "backend"), str(ROOT / "prompts")]
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy-never-used")

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import anchor_common as ac

LIB = ROOT / "db" / "seeds" / "library"
BANK_SETTINGS = [
    "numeracy__bus_journey", "numeracy__train_station", "numeracy__farm_harvest", "numeracy__festival_sweets", "numeracy__school_garden", "numeracy__bird_watching",
    "numeracy__village_market", "numeracy__bangle_stall", "numeracy__kite_making", "numeracy__village_fair", "numeracy__building_a_hut", "numeracy__tailor_s_shop",
    "r1_literacy__school_garden", "r1_literacy__the_class_picnic", "r1_literacy__the_village_well", "r1_literacy__rainy_season", "r1_literacy__village_market",
    "r1_literacy__a_visit_to_the_doctor", "r1_literacy__the_clever_crow", "r1_literacy__the_moon_at_night", "r1_literacy__a_letter_from_grandmother",
    "r1_literacy__the_fair", "r1_literacy__the_lost_kitten",
    # restored 30 Nov: without them 7 Hindi skills had one setting only, and L0.1.1's lesson day had none for all three groups
    "r1_literacy__the_post_office", "r1_literacy__the_cricket_match", "r1_literacy__the_honey_bees", "r1_literacy__making_rotis", "r1_literacy__the_friendly_elephant",
]
RESTORED = set(BANK_SETTINGS[-5:])
BANK_HANDS_ON = ["ANC-N-006", "ANC-N-008", "ANC-L-002", "ANC-L-003", "ANC-L-005"]
GRADE = {"balvatika": "Balvatika", "grade_1": "Class 1", "grade_2": "Class 2", "grade_3": "Class 3"}
SUBJECT = {"numeracy": "Maths", "r1_literacy": "Hindi"}
TIER = {"exact": "written for this skill", "related": "written for a skill just before or after it", "topic_area": "same topic area only",
        "loose": "any anchor for the grade (weak)", "semantic": "nearest in meaning", None: "NONE for this grade"}
# colour words as WHOLE words (a prefix would catch हर, "every", in almost every line)
_DEV = "\u0900-\u097F"
COLOUR = re.compile(rf"(?<![{_DEV}])(रंगीन|रंग|रंगों|लाल|पीला|पीली|पीले|हरा|हरी|हरे|नीला|नीली|नीले|गुलाबी|नारंगी|बैंगनी|भूरा|भूरी)(?![{_DEV}])")
HEAD = PatternFill("solid", fgColor="1F4E78")
PROPOSED = PatternFill("solid", fgColor="DDEBF7")
REVIEW = PatternFill("solid", fgColor="FFF2CC")
WEAK = PatternFill("solid", fgColor="F8CBAD")
WRAP = Alignment(wrap_text=True, vertical="top")
REVIEW_COLS = ["Reviewer verdict", "Every group included?", "Skills it really fits", "Reviewer notes"]


def sheet(wb, title, headers, widths, rows, review=False, proposed_cols=(), freeze="C2"):
    ws = wb.create_sheet(title)
    cols = headers + (REVIEW_COLS if review else [])
    ws.append(cols)
    for i, name in enumerate(cols, 1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="BF8F00") if i > len(headers) else (PatternFill("solid", fgColor="2F75B5") if name in proposed_cols else HEAD)
        c.alignment = WRAP
    for r in rows:
        ws.append(list(r) + ([""] * len(REVIEW_COLS) if review else []))
    for i, w in enumerate(widths + ([16, 14, 24, 40] if review else []), 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    pidx = {i for i, n in enumerate(cols, 1) if n in proposed_cols}
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = WRAP
            if review and c.column > len(headers):
                c.fill = REVIEW
            elif c.column in pidx:
                c.fill = PROPOSED
    if review and rows:
        n = len(rows) + 1
        v = DataValidation(type="list", formula1='"Keep as it is,Keep with fixes,Archive,Drop"', allow_blank=True)
        g = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
        ws.add_data_validation(v); ws.add_data_validation(g)
        v.add(f"{get_column_letter(len(headers) + 1)}2:{get_column_letter(len(headers) + 1)}{n}")
        g.add(f"{get_column_letter(len(headers) + 2)}2:{get_column_letter(len(headers) + 2)}{n}")
    ws.freeze_panes = freeze
    ws.auto_filter.ref = ws.dimensions
    return ws


def lib(kind):
    out = []
    for f in sorted((LIB / kind).glob("*.json")):
        out.append(json.loads(f.read_text(encoding="utf-8")))
    return out


def read_proposal(path):
    """{anchor id: (verdict, note)} from the AI review's 'All 64 Triage' sheet; {} without one."""
    if not path:
        return {}
    wb = load_workbook(path, read_only=True, data_only=True)
    if "All 64 Triage" not in wb.sheetnames:
        return {}
    rows = list(wb["All 64 Triage"].iter_rows(values_only=True))
    h = list(rows[0])
    iid, iv, inote = h.index("Anchor ID"), h.index("Verdict"), h.index("Reviewer Notes")
    return {r[iid]: (r[iv] or "", r[inote] or "") for r in rows[1:] if r and r[iid]}


def colours(text):
    return sorted(set(COLOUR.findall(text or "")))


async def build(db, out_path, proposal):
    from app.services import group_skills as gs
    from orchestrate import fetch_anchor_activity
    comps = {r["id"]: r for r in await db.fetch("""SELECT c.id, c.name_en, c.name_hi, c.grade_level, c.sort_order, s.name_en AS sub_en, s.name_hi AS sub_hi, s.domain_id
                                                   FROM competencies c JOIN subdomains s ON s.id = c.subdomain_id WHERE c.is_active ORDER BY s.domain_id, s.sort_order, c.sort_order""")}
    order = {cid: i for i, cid in enumerate(comps)}

    def skills_txt(ids):
        return "\n".join(f"{i}  {comps[i]['name_en']}" if i in comps else i for i in sorted(ids or [], key=lambda x: order.get(x, 999)))

    def topics_txt(ids):
        seen = []
        for i in sorted(ids or [], key=lambda x: order.get(x, 999)):
            if i in comps and f"{comps[i]['sub_en']} ({comps[i]['sub_hi']})" not in seen:
                seen.append(f"{comps[i]['sub_en']} ({comps[i]['sub_hi']})")
        return "\n".join(seen)

    settings = {s["key"]: s for s in lib("setting")}
    tasks = collections.defaultdict(list)                 # setting -> [(skill, task, answer, set)]
    for t in lib("tasks") + lib("tasks_extra"):
        for task in (t.get("content") or {}).get("tasks") or []:
            tasks[task.get("setting")].append((t.get("skill_id"), task.get("task_hi", ""), task.get("answer_hi", ""), "top-up" if t.get("piece") == "tasks_extra" else "first set"))
    skills_of = {k: {x[0] for x in v} for k, v in tasks.items()}
    anchors = {a["id"]: a for a in await db.fetch("""SELECT id, domain_id, title_en, title_hi, description_en, template_body, primary_competency_ids, secondary_competency_ids,
                                                           grade_range, duration_minutes, tlm_ids, source, is_active FROM anchor_activities ORDER BY domain_id, id""")}

    # ---- the bank ----
    bank_rows, colour_hits = [], []
    for n, key in enumerate(BANK_SETTINGS + BANK_HANDS_ON, 1):
        pv, pn = proposal.get(key, ("", ""))
        if key in settings:
            s, c = settings[key], settings[key].get("content") or {}
            sk = skills_of.get(key, set())
            whole = " ".join(str(c.get(f) or "") for f in ("board_hi", "narration_hi", "opening_question_hi", "closing_question_hi")) + " " + " ".join(c.get("materials_hi") or [])
            col = colours(whole)
            if col:
                colour_hits.append(f"{key}: {', '.join(col)}")
            group_tasks = "\n\n".join(f"{sid} ({GRADE.get(comps[sid]['grade_level'], '') if sid in comps else ''}): {t}" for sid, t, _, _ in
                                      sorted(tasks.get(key, []), key=lambda x: order.get(x[0], 999)))
            if key in RESTORED:
                pv = "Keep (restored)"
                pn = ("Restored 30 Nov: without it some Hindi skills had only one setting" + (", and L0.1.1's lesson day had no setting for all three groups" if "friendly_elephant" in key else "")
                      + (". " + pn if pn and "Redundant" not in pn and "Low-yield" not in pn else ""))
            bank_rows.append([n, key, "Quick-plan setting", SUBJECT.get(s.get("domain_id")), c.get("title_en", ""), c.get("title_hi", ""), topics_txt(sk), len(sk), skills_txt(sk),
                              c.get("board_hi", ""), c.get("narration_hi", ""), c.get("opening_question_hi", ""), c.get("closing_question_hi", ""), "\n".join(c.get("materials_hi") or []),
                              group_tasks, ", ".join(col) if col else "none", pv, pn, s.get("review_status", "")])
        else:
            a = anchors.get(key)
            if not a:
                continue
            sk = list(a["primary_competency_ids"] or []) + list(a["secondary_competency_ids"] or [])
            col = colours(a["template_body"])
            bank_rows.append([n, key, "AI template, hands-on (AI plans only: needs quick-plan tasks)", SUBJECT.get(a["domain_id"]), a["title_en"], a["title_hi"], topics_txt(sk), len(sk),
                              skills_txt(sk), "", a["template_body"], "", "", ", ".join(a["tlm_ids"] or []), "(none: the AI writes each group's part)",
                              ", ".join(col) if col else "none", pv, pn, a["source"]])
    sheet(wb_holder[0], "Bank (33)", ["No", "Key", "Kind", "Subject", "Title", "शीर्षक", "Topic areas", "Skills", "Skills with a task", "Board drawing", "Story (or the template)",
                                      "Opening question", "Closing question", "Materials", "What each group does (every task)", "Colour words (to check)", "Proposed verdict", "Proposed fix", "Status"],
          [5, 26, 16, 8, 22, 22, 26, 7, 32, 48, 52, 30, 30, 26, 70, 14, 14, 40, 11], bank_rows, review=True, proposed_cols=("Proposed verdict", "Proposed fix"))

    # ---- coverage ----
    bank_set = set(BANK_SETTINGS)
    cov_rows, two, missing_day = [], [], []
    for cid, c in comps.items():
        opts = sorted(k for k in bank_set if cid in skills_of.get(k, set()))
        b = await gs.derived_beginner_id(db, cid)
        p = await gs.derived_proficient_id(db, cid)
        day = sorted(k for k in bank_set if k.startswith(c["domain_id"]) and {b, cid, p} <= skills_of.get(k, set()))
        try:
            a = await fetch_anchor_activity(db, c["domain_id"], c["grade_level"], cid)
        except Exception:
            a = None
        status = "Strong (2+)" if len(opts) >= 2 else ("Covered (1)" if opts else "Gap")
        if len(opts) == 2:
            two.append(cid)
        if not day:
            missing_day.append(cid)
        cov_rows.append([cid, SUBJECT.get(c["domain_id"]), GRADE.get(c["grade_level"]), f"{c['sub_en']} ({c['sub_hi']})", c["name_en"], c["name_hi"], len(opts), "\n".join(opts), status,
                         f"{b} / {cid} / {p}", "\n".join(day) if day else "NONE", f"{a.id}  {a.title_en}" if a else "—", TIER.get(a.match_quality if a else None)])
    ws = sheet(wb_holder[0], "Skill coverage", ["Skill", "Subject", "Grade", "Topic area", "Skill (English)", "कौशल", "Bank settings with a task", "Which", "Coverage status",
                                                "Lesson day: Beginner / Progressor / Proficient skills", "Bank settings with a task for all three", "AI anchor the app picks today", "How close (today)"],
               [9, 8, 10, 26, 34, 30, 9, 30, 12, 26, 30, 28, 26], cov_rows, freeze="B2")
    for row in ws.iter_rows(min_row=2):
        if row[8].value != "Strong (2+)":
            row[8].fill = WEAK
        if row[10].value == "NONE":
            row[10].fill = WEAK

    # ---- tasks ----
    task_rows = []
    for key, lst in sorted(tasks.items()):
        for sid, t, ans, which in sorted(lst, key=lambda x: order.get(x[0], 999)):
            cc = comps.get(sid) or {}
            task_rows.append([key, "yes" if key in bank_set else "no", SUBJECT.get(cc.get("domain_id"), ""), sid, cc.get("name_en", ""), GRADE.get(cc.get("grade_level"), ""),
                              f"{cc.get('sub_en', '')} ({cc.get('sub_hi', '')})" if cc else "", t, ans, which, ", ".join(colours(t)) or ""])
    sheet(wb_holder[0], "Quick-plan tasks", ["Setting", "In the bank", "Subject", "Skill", "Skill name", "Grade", "Topic area", "What the group does", "Answer", "Set", "Colour words"],
          [26, 8, 8, 9, 32, 10, 26, 70, 28, 10, 12], task_rows, freeze="E2")

    # ---- archived ----
    arch = []
    for key, s in sorted(settings.items()):
        if key in bank_set:
            continue
        pv, pn = proposal.get(key, ("", ""))
        c = s.get("content") or {}
        arch.append([key, "Quick-plan setting", SUBJECT.get(s.get("domain_id")), c.get("title_en", ""), c.get("title_hi", ""), len(skills_of.get(key, set())), skills_txt(skills_of.get(key, set())), pv or "Archive", pn])
    for aid, a in anchors.items():
        if aid in BANK_HANDS_ON:
            continue
        pv, pn = proposal.get(aid, ("", ""))
        sk = list(a["primary_competency_ids"] or []) + list(a["secondary_competency_ids"] or [])
        arch.append([aid, "AI template", SUBJECT.get(a["domain_id"]), a["title_en"], a["title_hi"], len(sk), skills_txt(sk), pv or "Retire", pn or "Replaced by a quick-plan setting of the bank"])
    sheet(wb_holder[0], "Archived", ["Key", "Kind", "Subject", "Title", "शीर्षक", "Skills", "Which", "Proposed", "Why"], [28, 14, 8, 24, 22, 7, 34, 14, 50], arch,
          proposed_cols=("Proposed", "Why"))

    ai_rows = [[a["id"], SUBJECT.get(a["domain_id"]), a["title_en"], a["title_hi"], topics_txt(list(a["primary_competency_ids"] or []) + list(a["secondary_competency_ids"] or [])),
                skills_txt(a["primary_competency_ids"]), skills_txt(a["secondary_competency_ids"]), ", ".join(GRADE.get(g, g) for g in a["grade_range"] or []), a["duration_minutes"],
                a["description_en"], a["template_body"], "in the bank" if a["id"] in BANK_HANDS_ON else "retired in the proposal"] for a in anchors.values()]
    sheet(wb_holder[0], "AI anchors (14)", ["ID", "Subject", "Title", "शीर्षक", "Topic area", "Written for", "Also fits", "Grades", "Minutes", "What it is", "The template (in full)", "Proposal"],
          [11, 8, 24, 22, 26, 34, 34, 16, 8, 34, 80, 14], ai_rows)
    return {"bank": len(bank_rows), "colour": colour_hits, "two_options": two, "no_day_setting": missing_day, "gaps": [r[0] for r in cov_rows if r[8] != "Strong (2+)"],
            "tasks": len(task_rows), "archived": len(arch), "n_maths": sum(1 for k in BANK_SETTINGS if k.startswith("numeracy")), "n_hindi": sum(1 for k in BANK_SETTINGS if k.startswith("r1_"))}


wb_holder = [None]


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--proposal", help="the AI review's workbook (its 'All 64 Triage' sheet): verdicts and fix notes shown as PROPOSED")
    ac.add_db_args(ap)
    args = ap.parse_args()
    wb = Workbook()
    wb_holder[0] = wb
    rd = wb.active
    rd.title = "Read me"
    db = await ac.connect(args)
    try:
        info = await build(db, args.out, read_proposal(args.proposal))
    finally:
        await db.close()

    lines = [
        ("Ankur Saathi: the proposed anchor bank, for review", True, 14),
        (f"Made {datetime.date.today():%d %b %Y} from the lab database and the block library. Changes here do not change the app.", False, 11),
        ("", False, 11),
        ("What an anchor is: the whole-class opening of a lesson (a story or a scene on the board) that each of the three groups joins at its own level.", False, 11),
        (f"The proposed bank: {info['bank']} anchors = {info['n_maths'] + info['n_hindi']} quick-plan settings ({info['n_maths']} Maths, {info['n_hindi']} Hindi) "
         "+ 5 hands-on AI templates. The other settings and the other 9 AI templates would be archived (sheet Archived).", False, 11),
        ("The proposal (blue columns) was written by an AI review and checked against the library by code. NOTHING in it is a human review yet: the yellow columns are for you.", False, 11),
        ("", False, 11),
        ("Look at these first", True, 13),
        (f"1. Colour (a black-and-white board, and children who cannot read colour words): {len(info['colour'])} bank settings mention a colour word in their board drawing, story, questions or materials (a word, not always a need for coloured chalk: read each): "
         + "; ".join(info["colour"]) + ".", False, 11),
        (f"2. Skills with only TWO settings in the bank ({len(info['two_options'])}): their lessons will see the same two stories in turn. " + ", ".join(info["two_options"]) + ".", False, 11),
        ("3. Coverage: " + ("every skill has 2 or more settings, and every lesson day has a setting with a task for all three groups." if not info["gaps"] and not info["no_day_setting"]
                            else f"skills under 2 settings: {', '.join(info['gaps']) or 'none'}; lesson days with no setting for all three groups: {', '.join(info['no_day_setting']) or 'none'}."), False, 11),
        ("4. The 5 hands-on AI templates have no ready task per group, so a quick plan cannot use them until those tasks are written (they are counted nowhere in Skill coverage).", False, 11),
        ("5. Every quick-plan setting and task was drafted by AI and has not been reviewed.", False, 11),
        ("", False, 11),
        ("How to review (the yellow columns of 'Bank (33)')", True, 13),
        ("Reviewer verdict: Keep as it is / Keep with fixes / Archive / Drop.", False, 11),
        ("Every group included?: can the Beginners do their part without the higher groups' skill, and does the closing question include every child?", False, 11),
        ("Skills it really fits: the skill IDs it suits, if different.   Reviewer notes: too long for the time, board too busy, words the children cannot read, anything else.", False, 11),
        ("'What each group does' lists every task written for that setting, one per skill: a lesson uses the three of that day's groups.", False, 11),
        ("Filters are on every sheet: filter by Subject, Topic area or Grade to review one area at a time.", False, 11),
    ]
    for text, bold, size in lines:
        rd.append([text])
        cell = rd.cell(row=rd.max_row, column=1)
        cell.font = Font(bold=bold, size=size)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    rd.column_dimensions["A"].width = 160
    wb.save(args.out)
    print(f"written {args.out}")
    for k, v in info.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    asyncio.run(main())
