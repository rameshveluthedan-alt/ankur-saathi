"""
Photo marking, part 2 of handover item 10: for a plain sum or a missing-number problem, CODE judges the child's answer (the AI only reads the
digits). Shows BEFORE (the AI's is_correct as it was) and AFTER (code's judgement) on constructed model outputs: the repository holds no stored
readings of real photos, and a real-photo comparison needs the AI (scripts/eval_vision.py). No database, no model.

    python backend/tests/test_answer_overrides.py
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import copy
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts")]
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
from vision_analysis import apply_answer_key_checks, apply_copy_checks, rescore, derive_status

failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


PROGRESSOR = {"type": "computation", "achieved": {"min_accuracy": 0.8, "sessions_required": 2, "no_persistent_misconception": True}, "not_achieved": {"max_accuracy": 0.4, "or_cannot_attempt": True}}

# the printed worksheet (Progressor, 6 required): the key is what the plan holds
KEY = [{"number": 1, "problem_hi": "47 + 28 = ___", "answer": "75"}, {"number": 2, "problem_hi": "36 + 49 = ___", "answer": "85"},
       {"number": 3, "problem_hi": "58 + 25 = ___", "answer": "83"}, {"number": 4, "problem_hi": "44 + ___ = 81", "answer": "37"},
       {"number": 5, "problem_hi": "राम के पास 36 आम हैं। श्याम ने 27 आम और दिए। कुल कितने आम?", "answer": "63"}, {"number": 6, "problem_hi": "65 + 18 = ___", "answer": "83"}]


def prob(n, written, is_correct, **kw):
    p = {"number": n, "extracted_answer": written, "is_correct": is_correct, "confidence": "high", "attempted": written not in (None, "")}
    p.update(kw)
    return p


def sheet(*problems):
    return {"roll_number": 7, "problems": list(problems), "summary": {}}


def score(child, apply_override):
    child = copy.deepcopy(child)
    apply_copy_checks(child, KEY)
    ov = apply_answer_key_checks(child, KEY) if apply_override else []
    s = rescore(child, 6)
    return s["correct"], s["total_problems"], s["accuracy"], derive_status(s, PROGRESSOR, []), ov, child


print("the before / after on a sheet where the AI slips in both directions")
# the child's real answers: 1 right (75), 2 right (85), 3 WRONG (written 81), 4 right (37), 5 word problem right (63), 6 WRONG (written 91)
slipping = sheet(prob(1, "75", False, diagnosed_misconception="N2.3.2-M1"),        # the AI marked a right answer wrong (misread)
                 prob(2, "85", True),
                 prob(3, "81", True),                                              # the AI marked a wrong answer right
                 prob(4, "37", True),
                 prob(5, "63", True),
                 prob(6, "91", False, diagnosed_misconception="N2.3.2-M1"))
b = score(slipping, False)
a = score(slipping, True)
print(f"      BEFORE (the AI's marks): {b[0]}/{b[1]} = {b[2]}  -> {b[3]}")
print(f"      AFTER  (code's marks)  : {a[0]}/{a[1]} = {a[2]}  -> {a[3]}")
for o in a[4]:
    print(f"        problem {o['problem']} ({o['problem_hi']}): child wrote {o['extracted_answer']}, the sum is {o['computed_answer']}: AI {o['model_is_correct']} -> code {o['code_is_correct']}")
check("before: the AI's two slips cancel to 4 of 6", (b[0], b[1]) == (4, 6), b[:4])
check("after: the right answers are 1, 2, 4, 5 (4 of 6), and problems 1 and 3 changed", (a[0], a[1]) == (4, 6) and [o["problem"] for o in a[4]] == [1, 3], a[:4])
check("the overrides say what each side said", a[4][0]["model_is_correct"] is False and a[4][0]["code_is_correct"] is True and a[4][1]["model_is_correct"] is True and a[4][1]["code_is_correct"] is False, a[4])
ch = a[5]["problems"]
check("a problem turned right loses the AI's diagnosed mistake; one turned wrong gets none; both are marked as judged by code",
      ch[0]["diagnosed_misconception"] is None and ch[2].get("diagnosed_misconception") is None and ch[0]["is_correct_by"] == "code" and ch[2]["is_correct_by"] == "code" and "is_correct_by" not in ch[1])

print("a sheet where one slip changes the level")
one_slip = sheet(prob(1, "75", False), prob(2, "85", True), prob(3, "83", True), prob(4, "37", True), prob(5, "63", True), prob(6, "83", True))
b, a = score(one_slip, False), score(one_slip, True)
print(f"      BEFORE: {b[0]}/{b[1]} = {b[2]} -> {b[3]}    AFTER: {a[0]}/{a[1]} = {a[2]} -> {a[3]}")
check("a right answer the AI marked wrong (5 of 6 -> 6 of 6) is corrected: 5/6 stays 'achieved' but the count is right", (b[0], a[0]) == (5, 6), (b, a))
wrong_both = sheet(prob(1, "75", True), prob(2, "85", True), prob(3, "83", True), prob(4, "36", True), prob(5, "63", True), prob(6, "83", True))
b, a = score(wrong_both, False), score(wrong_both, True)
check("a wrong answer the AI marked right (6 of 6 -> 5 of 6) is corrected", (b[0], a[0]) == (6, 5), (b, a))

print("sheets where the AI's slips change the child's level")
misread = sheet(prob(1, "75", False), prob(2, "85", True), prob(3, "83", False), prob(4, "37", True), prob(5, "63", True), prob(6, "83", True))
b, a = score(misread, False), score(misread, True)
print(f"      two right answers read as wrong:   BEFORE {b[0]}/{b[1]} -> {b[3]}    AFTER {a[0]}/{a[1]} -> {a[3]}")
check("two right answers marked wrong: partly achieved -> achieved", (b[3], a[3]) == ("partially_achieved", "achieved") and (b[0], a[0]) == (4, 6), (b[:4], a[:4]))
lenient = sheet(prob(1, "75", True), prob(2, "58", True), prob(3, "38", True), prob(4, "37", True), prob(5, "63", True), prob(6, "83", True))
b, a = score(lenient, False), score(lenient, True)
print(f"      two wrong answers passed as right: BEFORE {b[0]}/{b[1]} -> {b[3]}    AFTER {a[0]}/{a[1]} -> {a[3]}")
check("two wrong answers marked right: achieved -> partly achieved", (b[3], a[3]) == ("achieved", "partially_achieved") and (b[0], a[0]) == (6, 4), (b[:4], a[:4]))

print("what code leaves to the AI")
def overrides(*problems):
    return apply_answer_key_checks(sheet(*problems), KEY)
check("the AI and code agree: nothing recorded", overrides(prob(1, "75", True), prob(2, "80", False)) == [])
check("a word problem is never judged by code", overrides(prob(5, "99", True)) == [])
check("an unreadable or unsure answer is left (needs_verification, low confidence)", overrides(prob(1, "6?", None, confidence="needs_verification"), prob(2, "80", True, confidence="low")) == [])
check("a blank answer is left", overrides(prob(1, None, None, attempted=False), prob(2, "", False)) == [])
check("...'७५' and 'पचासी' are left; a spaced '8 3' is read as 83", [o["problem"] for o in overrides(prob(1, "७५", False), prob(2, "पचासी", True), prob(3, "8 3", False))] == [3])
check("a problem the child copied differently is left (apply_copy_checks set it aside)", overrides(prob(1, "75", False, copy_error=True)) == [])
check("a problem the key does not list, or a writing task, is left", overrides(prob(9, "5", False), prob(1, "x", False, checklist_met=[True, False])) == [])
check("a model that gave is_correct None on a clear digit answer is decided by code", [o["code_is_correct"] for o in overrides(prob(2, "85", None))] == [True])
check("no key, odd results: no crash", apply_answer_key_checks({}, None) == [] and apply_answer_key_checks({"problems": [None, "x"]}, KEY) == [] and apply_answer_key_checks({"problems": [prob(1, "75", False)]}, [None, "x"]) == [])

print()
if failures:
    print(f"{len(failures)} FAILED: {failures}")
    sys.exit(1)
print("ALL PASSED")
