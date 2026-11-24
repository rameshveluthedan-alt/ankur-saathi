"""
Maths answer keys are computed by code (handover item 10, part 1): a plain sum, difference or product, or a missing-number problem, gets the
answer arithmetic gives, over whatever the model wrote; word problems and everything else are never touched. Also an audit of the keys already
stored: the recorded sample plans and the block library must already agree with the arithmetic. No database, no model.

    python backend/tests/test_answer_keys.py
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import copy
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts")]
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
from app.services.answer_keys import solve, compute_answer_keys, compute_plan_answer_keys, fix_plan_answer_keys
from app.services import library_pieces

failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


print("solve: what code can work out")
cases = {
    "23 + 14": 37, "23 + 14 = ___": 37, "23 + 14 = ?": 37, "27 + 15 = ___ (हासिल के साथ)": 42, "45 − 12 = ___": 33, "45 - 12": 33, "6 × 7": 42, "6 x 7 = ___": 42,
    "44 + ___ = 81": 37, "___ + 29 = 74": 45, "50 − ___ = 18": 32, "___ − 18 = 32": 50, "6 × ___ = 42": 7, "___ × 7 = 42": 6,
    "१२ + 5": None, "राम के पास 36 आम हैं। श्याम ने उसे 27 आम और दिए। कुल कितने आम?": None, "36 + 27 आम": None,
    "12 − 30": None, "___ + 29 = 20": None, "5 × ___ = 42": None, "0 × ___ = 5": None, "": None, None: None, "tens and ones: 3 + 4 + 5": None,
}
for text, want in cases.items():
    got = solve(text)
    check(f"{text!r} -> {want}", got == want, got)

print("compute_answer_keys")
ws = {"problems": [{"number": 1, "problem_hi": "23 + 14", "answer": "36"}, {"number": 2, "problem_hi": "राम के पास 3 आम हैं", "answer": "x"},
                   {"number": 3, "problem_hi": "45 − 12 = ___", "answer": "33"}, {"number": 4, "problem_hi": "6 × 7", "answer": "41"},
                   {"number": 5, "problem_hi": "44 + ___ = 81", "answer": "47"}, {"number": 6, "problem_hi": "___ + 29 = 74", "answer": " 45 "},
                   {"number": 7, "problem_hi": "999 + 1", "answer": "1,000"}, {"number": 8, "problem_hi": "56 + 58", "answer": "114"}, {"number": 9, "problem_hi": "56 + 58", "answer": None}]}
log = compute_answer_keys(ws)
a = {p["number"]: p["answer"] for p in ws["problems"]}
check("wrong keys are replaced (1, 4, 5, 9) and logged", [l.split(":")[0] for l in log] == ["problem 1", "problem 4", "problem 5", "problem 9"] and
      (a[1], a[4], a[5], a[9]) == ("37", "42", "37", "114"), (log, a))
check("right keys, even with spaces, stay as they are", a[3] == "33" and a[6] == " 45 " and a[8] == "114")
check("a word problem's key is never touched", a[2] == "x")
check("a key that differs only by a thousands separator is left alone", a[7] == "1,000")
check("running it twice changes nothing more", compute_answer_keys(ws) == [])
check("an odd worksheet does nothing", compute_answer_keys({}) == [] and compute_answer_keys(None) == [] and compute_answer_keys({"problems": ["x", None]}) == [])

print("a whole plan")
plan = {"worksheets": {"beginner": {"problems": [{"number": 1, "problem_hi": "12 + 13", "answer": "26"}]},
                       "progressor": {"problems": [{"number": 1, "problem_hi": "12 + 13", "answer": "25"}]}, "proficient": "x"}}
log = compute_plan_answer_keys(plan)
check("each group's sheet is fixed and the line names the group", len(log) == 1 and log[0].startswith("beginner problem 1") and plan["worksheets"]["beginner"]["problems"][0]["answer"] == "25", log)
check("an odd plan does nothing", compute_plan_answer_keys({}) == [] and compute_plan_answer_keys(None) == [])
plan = {"worksheets": {"beginner": {"problems": [{"number": 2, "problem_hi": "12 + 13", "answer": "26"}, {"number": 3, "problem_hi": "10 + 10", "answer": "20"}]}}}
fx = fix_plan_answer_keys(plan)
check("the changes come back as records to keep with the plan (group, problem, the question, the model's answer, the computed one); right keys leave none",
      fx == [{"group": "beginner", "problem": 2, "problem_hi": "12 + 13", "model_answer": "26", "computed_answer": "25"}], fx)
check("a plan with every key right gives an empty list; odd plans too", fix_plan_answer_keys(plan) == [] and fix_plan_answer_keys({}) == [] and fix_plan_answer_keys(None) == [])

print("the block library uses the same rules")
check("library_pieces.compute_answer_keys is the shared function", library_pieces.compute_answer_keys is compute_answer_keys)

print("the keys already stored: the recorded sample plans and the block library")
bad = []
n = 0
for f in sorted((ROOT / "db" / "seeds" / "sample_plans").glob("*.json")):
    pl = json.loads(f.read_text(encoding="utf-8"))
    for g, ws in (pl.get("worksheets") or {}).items():
        for p in (ws or {}).get("problems") or []:
            v = solve(p.get("problem_hi"))
            if v is not None:
                n += 1
                if str(p.get("answer")).strip() != str(v):
                    bad.append((f.name, g, p.get("number"), p.get("problem_hi"), p.get("answer"), v))
check(f"recorded sample plans: {n} sums checked, every key right", n > 0 and not bad, bad[:5])
bad, n, files = [], 0, 0
for f in sorted((ROOT / "db" / "seeds" / "library").rglob("*.json")):
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        continue
    ws = ((rec.get("content") or {}).get("worksheet") if isinstance(rec, dict) else None)
    if not isinstance(ws, dict):
        continue
    files += 1
    for p in ws.get("problems") or []:
        v = solve(p.get("problem_hi"))
        if v is not None:
            n += 1
            if str(p.get("answer")).strip() != str(v):
                bad.append((f.name, p.get("number"), p.get("problem_hi"), p.get("answer"), v))
check(f"block library: {n} sums in {files} pieces checked, every key right", n > 0 and not bad, bad[:5])

print()
if failures:
    print(f"{len(failures)} FAILED: {failures}")
    sys.exit(1)
print("ALL PASSED")
