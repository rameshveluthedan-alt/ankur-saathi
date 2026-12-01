"""
English medium, step 3 (1 Dec 2026): an English-medium plan's printed maths sheet has its own labels in English only (roll number, date, instructions,
example, answer, the H / T / O boxes, 'extra', the board line, the carry hint), and its photos are marked with an English prompt (English handwriting
rules, the skill's English name, answers in digits or words). A Hindi sheet and the Hindi prompts are unchanged. No database, no model.

    python backend/tests/test_english_print.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts")]

from app.services import worksheet_service as ws
import vision_analysis as va

DEV = re.compile(r"[ऀ-ॿ]+")
failures = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def sheet(medium):
    p = {"worksheets": {"progressor": {"instructions_hi": "Add. Write the carry in the small box.", "instructions_en": "Add. Write the carry in the small box.", "required_count": 3,
         "example_block": {"problem_hi": "27 + 15 = ___", "answer": "42", "show_pv_grid": True, "pv_columns": 2, "row1_t": "2", "row1_o": "7", "row2_t": "1", "row2_o": "5", "answer_t": "4", "answer_o": "2"},
         "problems": [{"number": 1, "problem_hi": "34 + 28 = ___", "answer": "62", "show_pv_grid": True}, {"number": 2, "problem_hi": "46 + 37 = ___", "answer": "83"},
                      {"number": 3, "problem_hi": "Ravi has 36 mangoes. He gets 27 more. How many in all?", "answer": "63"}, {"number": 4, "problem_hi": "58 + 25 = ___", "answer": "83"},
                      {"number": 5, "problem_hi": "Which has more?", "item_type": "compare_groups", "a": {"s": "●", "count": 6}, "b": {"s": "●", "count": 4}, "answer": "A", "board_hi": "A: 6, B: 4"}]}}}
    if medium:
        p["medium"] = medium
    return ws.render_worksheet(p, "progressor", "N2.3.2", "हासिल के साथ जोड़", "Adds 2-digit numbers with regrouping", "numeracy", "2026-12-04", class_numbers=True)


en, hi = sheet("en"), sheet(None)
check("English sheet: no Hindi at all", not DEV.findall(en), sorted(set(DEV.findall(en)))[:8])
for label in ("Class No.:", "Date:", "Instructions:", "Example:", "Answer:", "Do problems 1–3 first.", "To draw on the board:", "Ankur Saathi — Progressor Worksheet", '"carry"', '"Ex: "'):
    check(f"English sheet: {label}", label in en)
check("English sheet: the skill's English name is the title", "<title>N2.3.2 — Adds 2-digit numbers with regrouping — Ankur Saathi</title>" in en)
check("English sheet: the instruction is printed once (no repeat in grey)", en.count("Add. Write the carry in the small box.") == 1)
check("English sheet: the box sentence in English", "Only question 1 has the box." in en)
for label in ("कक्षा नं. (Class No.):", "दिनांक (Date):", "निर्देश (Instructions):", "उदा. (Example):", "उत्तर (Ans):", "द.(T)", "अतिरिक्त", "बोर्ड पर बनाने के लिए:", "अंकुर साथी", "हासिल"):
    check(f"Hindi sheet keeps: {label}", label in hi)
check("Hindi sheet: the Hindi title", "<title>N2.3.2 — हासिल के साथ जोड़ — अंकुर साथी</title>" in hi)

# photo marking
check("vision: the Hindi system prompt is the one it always was", va.vision_system_prompt("hi") is va.VISION_SYSTEM_PROMPT and "Hindi-medium worksheets" in va.VISION_SYSTEM_PROMPT)
sys_en = va.vision_system_prompt("en")
check("vision: the English system prompt has no Hindi rules", "Hindi" not in sys_en and not DEV.findall(sys_en) and "English-medium maths worksheets" in sys_en and "fourty-seven" in sys_en)
check("vision: the rest of the rules are the same", sys_en.split("5. **Never hallucinate")[1] == va.VISION_SYSTEM_PROMPT.split("5. **Never hallucinate")[1])
P = [{"number": 1, "problem_hi": "34 + 28 = ___", "answer": "62"}]
kw = dict(worksheet_level="progressor", competency_id="N2.3.2", competency_name_hi="हासिल के साथ जोड़", problems=P, misconceptions=[], group_roll_numbers=[1, 2])
u_en, u_hi = va.build_vision_prompt(**kw, medium="en", competency_name_en="Adds with regrouping"), va.build_vision_prompt(**kw)
check("vision: the English user prompt has no Hindi", not DEV.findall(u_en), DEV.findall(u_en))
check("vision: it names the skill in English and accepts number words", "N2.3.2 — Adds with regrouping" in u_en and "'forty-seven' and 47 are the same answer" in u_en)
check("vision: the Hindi user prompt is unchanged by the new arguments", u_hi == va.build_vision_prompt(**kw, medium="hi", competency_name_en="Adds with regrouping") and "प्रगतिशील" in u_hi)
check("vision: a literacy sheet is never English (medium is maths only)", "ENGLISH-MEDIUM SHEET" not in va.build_vision_prompt(**{**kw, "medium": "en"}, domain_id="r1_literacy"))

# the teacher's decision differs from the evidence: the reason in English too
r_en = va._explain_discrepancy_en("advance", "reteach", 0.4, {"N2.3.2-M1": 3})
check("discrepancy: an English reason", r_en.startswith("You chose to move on, but 40% accuracy") and "N2.3.2-M1" in r_en)
check("discrepancy: the other way round", va._explain_discrepancy_en("reteach", "advance", 0.9, {}).startswith("You chose to re-teach"))

if failures:
    print(f"\nFAILED: {len(failures)}")
    sys.exit(1)
print("\nALL OK")
