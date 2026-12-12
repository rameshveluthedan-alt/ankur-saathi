#!/usr/bin/env python3
"""
The knowledge libraries in one Excel workbook, for the education lead (or an AI reviewer) to review line by line (12 Dec 2026).
READ-ONLY: it reads the database.

    python scripts/export_knowledge_xlsx.py --env-file backend/.env -o C:\\dev\\plan_review\\knowledge_review.xlsx

Sheets
  Read me                 what each library is, where teachers and children see it, the three content rules, how to fill the review columns
  Mistakes (Maths)        the maths misconceptions: name (Hindi, English), what the child does, how to spot it, right and wrong examples, the fix
  Mistakes (Hindi)        the same for Hindi reading and writing
  Remedial activities     every step in English and Hindi, the mistakes it fixes, materials
  Teaching materials      the TLMs: what they are, how to make them, which skills use them
  Reading passages        the passage, its true word count, grade, the comprehension questions with answers
  Old anchor activities   the 14 AI anchor templates (no longer shown to teachers; the AI can still find them)
Each sheet has an automatic Check column (colour words: white chalk only; an elder with a singular verb: respectful Hindi) and yellow reviewer columns.
Requires: pip install openpyxl asyncpg
"""
import argparse
import asyncio
import json
import re
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import anchor_common as ac

HEAD, REVIEW, FLAG = PatternFill("solid", fgColor="1F4E78"), PatternFill("solid", fgColor="FFF2CC"), PatternFill("solid", fgColor="F8CBAD")
WRAP = Alignment(wrap_text=True, vertical="top")
REVIEW_COLS = ["Reviewer verdict", "Correct for our children?", "Fix needed", "Reviewer notes"]
GRADE = {"balvatika": "Balvatika", "grade_1": "Class 1", "grade_2": "Class 2", "grade_3": "Class 3"}
_DEV = "\u0900-\u097F"
COLOUR = re.compile(rf"(?<![{_DEV}])(रंगीन|रंग|रंगों|लाल|पीला|पीली|पीले|हरा|हरी|हरे|नीला|नीली|नीले|गुलाबी|नारंगी|बैंगनी|भूरा|भूरी)(?![{_DEV}])")
COLOUR_EN = re.compile(r"\b(colou?r(?:ed|s|ful|-cod\w*)?|crayons?|red|yellow|green|blue|pink|orange|purple|brown)\b", re.I)
ELDER = r"(दादी|दादा|नानी|नाना|माँ|मां|पापा|पिताजी|चाचा|चाची|काका|काकी|मामा|मामी|मौसी|बुआ|दीदी|भैया|शिक्षक|शिक्षिका|मास्टर जी|डॉक्टर|किसान)"
SINGULAR = re.compile(rf"{ELDER}(?:\s+[{_DEV}]+){{0,4}}?\s+(?:[{_DEV}]+\s+)?(है|था|थी|करता|करती|जाता|जाती|देता|देती|आता|आती)(?=[\s।,!?]|$)")


def check(*texts):
    t = " ".join(str(x or "") for x in texts)
    out = []
    c = sorted(set(COLOUR.findall(t)) | {w.lower() for w in COLOUR_EN.findall(t)})
    if c:
        out.append("colour: " + ", ".join(c))
    for sent in re.split(r"[।.!?]", t):
        m = SINGULAR.search(sent)
        if m and not re.search(r"(हैं|थे|करते|जाते|देते|आते)", sent):
            out.append("respect? " + sent.strip()[:60])
    return "; ".join(out)


def sheet(wb, title, headers, widths, rows, freeze="C2"):
    ws = wb.create_sheet(title)
    cols = headers + REVIEW_COLS
    ws.append(cols)
    for i, name in enumerate(cols, 1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="BF8F00") if i > len(headers) else HEAD
        c.alignment = WRAP
    for r in rows:
        ws.append(list(r) + [""] * len(REVIEW_COLS))
    for i, w in enumerate(widths + [16, 14, 40, 40], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ichk = headers.index("Check") + 1 if "Check" in headers else None
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = WRAP
            if c.column > len(headers):
                c.fill = REVIEW
            elif c.column == ichk and c.value:
                c.fill = FLAG
    if rows:
        n = len(rows) + 1
        v = DataValidation(type="list", formula1='"Keep as it is,Keep with fixes,Drop"', allow_blank=True)
        g = DataValidation(type="list", formula1='"Yes,Partly,No"', allow_blank=True)
        ws.add_data_validation(v); ws.add_data_validation(g)
        v.add(f"{get_column_letter(len(headers) + 1)}2:{get_column_letter(len(headers) + 1)}{n}")
        g.add(f"{get_column_letter(len(headers) + 2)}2:{get_column_letter(len(headers) + 2)}{n}")
    ws.freeze_panes = freeze
    ws.auto_filter.ref = ws.dimensions
    return ws


def js(v):
    return json.loads(v) if isinstance(v, str) else (v or [])


def lst(v):
    return ", ".join(v or [])


async def build(args):
    db = await ac.connect(args)
    try:
        skill = {r["id"]: (r["name_hi"], r["name_en"], r["grade_level"]) for r in await db.fetch("SELECT id, name_hi, name_en, grade_level FROM competencies")}
        mis = await db.fetch("SELECT * FROM misconceptions ORDER BY competency_id, sort_order, id")
        ints = await db.fetch("SELECT * FROM intervention_templates ORDER BY id")
        tlms = await db.fetch("SELECT * FROM tlm_references ORDER BY id")
        pas = await db.fetch("SELECT * FROM reading_passages ORDER BY id")
        anc = await db.fetch("SELECT * FROM anchor_activities ORDER BY id")
    finally:
        await db.close()

    wb = Workbook()
    rd = wb.active
    rd.title = "Read me"
    readme = [
        ("Ankur Saathi: the knowledge libraries, for review", True, 14),
        (f"{len(mis)} common mistakes, {len(ints)} remedial activities, {len(tlms)} teaching materials, {len(pas)} reading passages, {len(anc)} old anchor activities. Built from the database.", False, 11),
        ("", False, 11),
        ("Where each one shows up", True, 12),
        ("Mistakes: teachers pick them by their Hindi name when they mark worksheets; reports name them. The fix ('What to do') also goes into the AI's lesson plans.", False, 11),
        ("Remedial activities: progress reports suggest one for a child's mistake. The AI can also use them.", False, 11),
        ("Teaching materials: the AI names them in plans; the stick bundles (TLM-001) shape the place-value worksheet.", False, 11),
        ("Reading passages: children read them aloud in the reading check, with comprehension questions. Word count is the true count of words a child reads.", False, 11),
        ("Old anchor activities: no longer shown to teachers since the scene bank (30 Nov); the AI can still find them. Review only if they stay.", False, 11),
        ("", False, 11),
        ("The three content rules (11 Dec)", True, 12),
        ("1. White chalk only: nothing may depend on colour (no coloured chalk, colour-coding or crayons). Use a box, a double underline, a tick or circle, size or shape.", False, 11),
        ("2. Respectful Hindi for elders: दादी … हैं, रामू काका … जाते हैं.", False, 11),
        ("3. Realistic prices and quantities.", False, 11),
        ("The Check column (orange) flags colour words and an elder with a singular verb automatically. It can be wrong; your verdict decides.", False, 11),
        ("Already fixed on 12 Dec: colour in 10 entries (the fixes of 7 mistakes, 2 activities, 1 material), the bee fact in RP-008, respectful Hindi in RP-004, 'घर के पास' in RP-003, all word counts.", False, 11),
        ("", False, 11),
        ("How to review (yellow columns)", True, 12),
        ("Reviewer verdict: Keep as it is / Keep with fixes / Drop. Correct for our children?: is it true to what children in Pokhrama and Chennai do and know. Fix needed: the new wording. Notes: anything else.", False, 11),
        ("For mistakes, please check above all: is this a mistake our children really make, is the Hindi name one a teacher understands, and does the fix work in a class of 40 with a blackboard.", False, 11),
    ]
    for i, (t, bold, size) in enumerate(readme, 1):
        c = rd.cell(row=i, column=1, value=t)
        c.font = Font(bold=bold, size=size)
        c.alignment = Alignment(wrap_text=True)
    rd.column_dimensions["A"].width = 160

    H_MIS = ["ID", "Skill", "Skill (Hindi)", "Class", "Name (Hindi, what teachers see)", "Name (English)", "What the child does", "How to spot it",
             "Right example", "Wrong example", "What to do (goes into AI plans)", "Activities", "Severity", "How common", "Check"]
    W_MIS = [11, 8, 24, 9, 30, 28, 36, 36, 22, 26, 44, 13, 9, 11, 22]
    for subj, prefix in (("Maths", "N"), ("Hindi", "L")):
        rows = []
        for m in mis:
            if not m["competency_id"].startswith(prefix):
                continue
            s = skill.get(m["competency_id"], ("", "", ""))
            rows.append([m["id"], m["competency_id"], s[0], GRADE.get(s[2], s[2]), m["name_hi"], m["name_en"], m["error_pattern"], m["diagnostic_indicator"],
                         m["example_correct"], m["example_incorrect"], m["intervention_strategy"], lst(m["intervention_template_ids"]), m["severity"], m["frequency"],
                         check(m["name_hi"], m["name_en"], m["error_pattern"], m["intervention_strategy"])])
        sheet(wb, f"Mistakes ({subj})", H_MIS, W_MIS, rows)

    rows = []
    for t in ints:
        steps = js(t["steps"])
        en = "\n".join(f"{s.get('step')}. [{s.get('type')}, {s.get('duration_min')} min] {s.get('instruction_en', '')}" for s in steps)
        hi = "\n".join(f"{s.get('step')}. {s.get('instruction_hi', '')}" for s in steps)
        rows.append([t["id"], t["title_hi"], t["title_en"], t["description_en"], en, hi, lst(t["misconception_ids"]), lst(t["competency_ids"]), t["target_level"],
                     t["modality"], t["duration_minutes"], t["group_size"], lst(t["tlm_ids"]), "yes" if t["is_active"] is not False else "no",
                     check(t["title_hi"], t["description_en"], en, hi)])
    sheet(wb, "Remedial activities", ["ID", "Title (Hindi)", "Title (English)", "What it fixes", "Steps (English)", "Steps (Hindi)", "Mistakes", "Skills",
                                      "Level", "Kind", "Minutes", "Group", "Materials", "Active", "Check"],
          [12, 24, 24, 34, 60, 60, 16, 14, 10, 11, 8, 8, 10, 7, 22], rows)

    rows = [[t["id"], t["name_hi"], t["name_en"], t["description_en"], t["diy_instructions"], lst(t["competency_ids"]), t["availability"],
             check(t["name_hi"], t["description_en"], t["diy_instructions"])] for t in tlms]
    sheet(wb, "Teaching materials", ["ID", "Name (Hindi)", "Name (English)", "What it is", "How to make or get it", "Skills", "Availability", "Check"],
          [9, 26, 26, 44, 60, 22, 11, 22], rows)

    rows = []
    for p in pas:
        qs = "\n".join(f"{i}. ({q.get('type')}) {q.get('question_hi')} → {q.get('answer_hi')}" for i, q in enumerate(js(p["comprehension_questions"]), 1))
        cw = js(p["expected_cwpm"]) if p["expected_cwpm"] else {}
        rows.append([p["id"], p["title_hi"], p["passage_hi"], p["word_count"], GRADE.get(p["target_grade"], p["target_grade"]), p["difficulty"], qs,
                     f"{(cw.get('achieved') or {}).get('min', '')}+", lst(p["decoding_features"]), p["theme"], p["genre"], p["source"],
                     check(p["passage_hi"], qs)])
    sheet(wb, "Reading passages", ["ID", "Title", "Passage", "Words", "Class", "Difficulty", "Questions → answers", "Words/min to 'achieved'",
                                   "Decoding features", "Theme", "Genre", "Source", "Check"],
          [8, 18, 70, 7, 9, 9, 60, 10, 22, 10, 10, 9, 22], rows)

    rows = [[a["id"], a["title_hi"], a["title_en"], a["description_en"], a["template_body"], lst(a["primary_competency_ids"]), a["domain_id"],
             lst(a["grade_range"]) if isinstance(a["grade_range"], list) else a["grade_range"], a["duration_minutes"], lst(a["tlm_ids"]),
             check(a["title_hi"], a["description_en"], a["template_body"])] for a in anc]
    sheet(wb, "Old anchor activities", ["ID", "Title (Hindi)", "Title (English)", "What it is", "Template", "Skills", "Subject", "Classes", "Minutes", "Materials", "Check"],
          [10, 24, 24, 40, 70, 20, 10, 12, 8, 10, 22], rows)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    flagged = sum(1 for ws in wb.worksheets[1:] for r in ws.iter_rows(min_row=2, values_only=True)
                  if "Check" in [c.value for c in ws[1]] and r[[c.value for c in ws[1]].index("Check")])
    print(f"wrote {out}: {len(mis)} mistakes, {len(ints)} activities, {len(tlms)} materials, {len(pas)} passages, {len(anc)} old anchors; {flagged} row(s) flagged by the Check column")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", required=True)
    ac.add_db_args(ap)
    asyncio.run(build(ap.parse_args()))


if __name__ == "__main__":
    main()
