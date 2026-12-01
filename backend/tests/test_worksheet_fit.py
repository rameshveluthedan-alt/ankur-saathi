"""
A worksheet's instruction fits its questions (backend/app/services/worksheet_fit.py, 1 Dec 2026): an instruction that names a place-value box when
only some questions have one, or that says to break EACH number into places when some questions ask something else, is completed with one fixed
sentence naming the questions. Also an audit of the library and the sample plans, and the printed sheet. No database, no model.

    python backend/tests/test_worksheet_fit.py
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import copy
import glob
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts")]
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
from app.services import worksheet_fit as wf

failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


def q(n, text, box=False):
    return {"number": n, "problem_hi": text, "answer": "1", "row_type": "grid" if box else "plain", "show_pv_grid": box}


print("the pilot's sheet (N1.2.4 Progressor, 29 Nov)")
pilot = {"instructions_hi": "हर संख्या में दहाई और इकाई पहचानें और दहाई-इकाई के बॉक्स में लिखें।",
         "instructions_en": "Find the tens and ones in each number and write them in the tens-ones box.",
         "problems": [q(1, "46 को दहाई-इकाई के बॉक्स में लिखें", True), q(2, "पचहत्तर लिखिए", True), q(3, "81 में 8 का मान = ___"),
                      q(4, "5 दहाई और 9 इकाई = ___"), q(5, "63 = ___ दहाई ___ इकाई")]}
log = wf.fit_sheet(pilot)
check("the box is named only for questions 1 and 2, in Hindi", pilot["instructions_hi"].endswith("बॉक्स केवल प्रश्न 1 और 2 में है। बाकी प्रश्नों के उत्तर खाली जगह पर लिखें।"), pilot["instructions_hi"])
check("...and in English", pilot["instructions_en"].endswith("Only questions 1 and 2 have the box. Write the other answers in the blank."), pilot["instructions_en"])
check("...the instruction itself is kept", pilot["instructions_hi"].startswith("हर संख्या में दहाई और इकाई पहचानें"))
check("one line for the log", len(log) == 1 and log[0].startswith("box_some"), log)
check("a second pass adds nothing (a stored plan passes again)", wf.fit_sheet(pilot) == [] and pilot["instructions_hi"].count("बॉक्स केवल") == 1)

print("the pilot's other sheet (N2.2.2 Proficient)")
exp = {"instructions_hi": "हर संख्या को सैकड़ा, दहाई और इकाई में तोड़कर लिखें। जहाँ शून्य हो, वहाँ 0 ज़रूर लिखें।",
       "instructions_en": "Break each number into hundreds, tens and ones. Write 0 where a place is empty.",
       "problems": [q(1, "352 = ___ + ___ + ___"), q(2, "चार सौ छह अंकों में लिखें: ___"), q(3, "687 = ___ + ___ + ___"),
                    q(4, "905 = ___ + ___ + ___"), q(5, "741 में 4 का स्थानीय मान लिखें: ___")]}
wf.fit_sheet(exp)
check("question 2 (write in digits) is named; question 5 (a digit's value) is about the places, so not", exp["instructions_hi"].endswith("प्रश्न 2 में वही करें जो प्रश्न में लिखा है।"), exp["instructions_hi"])
check("...English, singular", exp["instructions_en"].endswith("In question 2, do what the question asks."), exp["instructions_en"])

print("left alone")
cases = {
    "every question has the box": {"instructions_hi": "हर संख्या को दहाई-इकाई के बॉक्स में लिखें।", "problems": [q(1, "46", True), q(2, "57", True)]},
    "already names its questions": {"instructions_hi": "संख्या अंकों में लिखें। पहले दो सवालों में अंक सैकड़ा-दहाई-इकाई के बॉक्स में लिखें।",
                                    "problems": [q(1, "चार सौ", True), q(2, "छह सौ", True), q(3, "नौ सौ")]},
    "a reading sheet's tick boxes (no place value)": {"instructions_hi": "अनुच्छेद तीन बार पढ़ें और हर बार एक खाने में सही का निशान लगाएँ।", "problems": [q(1, "गुड़िया का नाम क्या है?")]},
    "a number chart (not a place-value box)": {"instructions_hi": "संख्या चार्ट देखें, बिंदु गिनें और सही अंक लिखें।", "problems": [q(1, "●●● ___")]},
    "breaking words into parts (Hindi reading)": {"instructions_hi": "हर शब्द को टुकड़ों में तोड़ें और पढ़ें।", "problems": [q(1, "पढ़ें: किताबघर")]},
    "a boxed question counts as breaking the number": {"instructions_hi": "हर संख्या को सैकड़ा, दहाई और इकाई में तोड़कर लिखें।", "problems": [q(1, "473", True), q(2, "529 = ___ + ___ + ___")]},
    "no questions": {"instructions_hi": "हर संख्या को दहाई-इकाई के बॉक्स में लिखें।", "problems": []},
}
for name, ws in cases.items():
    before = copy.deepcopy(ws)
    check(name, wf.fit_sheet(ws) == [] and ws == before, ws.get("instructions_hi"))

print("no box at all")
none = {"instructions_hi": "हर सवाल हल करें। हासिल या उधार बॉक्स में दिखाएँ।", "instructions_en": "Solve each. Show the carry in the box.",
        "problems": [q(1, "एक पेड़ पर 24 चिड़ियाँ थीं, 15 और आईं।"), q(2, "83 − 27 = ___")]}
wf.fit_sheet(none)
check("says the box is not printed, and to draw it in the notebook", none["instructions_hi"].endswith("इस शीट पर बॉक्स नहीं छपा है। ज़रूरत हो तो कॉपी में बॉक्स खुद बनाएँ।"), none["instructions_hi"])
check("ड़ written as ड + nukta is read the same", wf.check_sheet({"instructions_hi": "हर संख्या को सैकड़ा में तोड़ें।", "problems": [q(1, "300 + 2"), q(2, "चार सौ लिखें")]}) == [("asks", [2])])
check("a drawn item (item_type) is not a question to name", wf.check_sheet({"instructions_hi": "दहाई-इकाई के बॉक्स में लिखें।",
      "problems": [q(1, "46", True), {"number": 2, "item_type": "symbol_grid", "problem_hi": "x"}]}) == [])

print("a plan: every group")
plan = {"worksheets": {"progressor": {"instructions_hi": "हर संख्या को दहाई-इकाई के बॉक्स में लिखें।", "problems": [q(1, "46", True), q(2, "81 में 8 का मान")]},
                       "beginner": {"instructions_hi": "गिनें।", "problems": [q(1, "●●")]}}}
lines = wf.check_worksheet_fit(plan)
check("the line names the group", len(lines) == 1 and lines[0].startswith("progressor: box_some"), lines)

print("audit: the library and the sample plans")
n, fixed, kinds = 0, 0, {}
for f in glob.glob(str(ROOT / "db" / "seeds" / "library" / "*" / "*.json")) + glob.glob(str(ROOT / "db" / "seeds" / "sample_plans" / "*.json")):
    d = json.load(open(f, encoding="utf-8"))
    sheets = [(d.get("content") or {}).get("worksheet")] if d.get("piece") else list(((d.get("plan", d)).get("worksheets") or {}).values())
    for ws in sheets:
        if not isinstance(ws, dict):
            continue
        n += 1
        ws = copy.deepcopy(ws)
        log = wf.fit_sheet(ws)
        fixed += bool(log)
        for line in log:
            kinds[line.split(":")[0]] = kinds.get(line.split(":")[0], 0) + 1
        if wf.check_sheet(ws):
            failures.append(f"audit: still a mismatch after the fix in {pathlib.Path(f).name}")
print(f"   {n} sheets, {fixed} completed: {kinds}")
check("the library has its sheets (over 500)", n > 500, n)
check("the known cases are found (40 or more sheets), and every one is fixed in one pass", fixed >= 40 and not [x for x in failures if x.startswith("audit")], fixed)

print("the printed sheet")
try:
    from app.services.worksheet_service import render_worksheet
    stored = {"worksheets": {"progressor": copy.deepcopy(pilot | {"instructions_hi": "हर संख्या में दहाई और इकाई पहचानें और दहाई-इकाई के बॉक्स में लिखें।",
                                                                  "instructions_en": "Write each in the box."})}}
    keep = copy.deepcopy(stored)
    html = render_worksheet(stored, "progressor", "N1.2.4", "दहाई-इकाई", "Tens and ones", "numeracy", "2026-12-01")
    check("a plan stored earlier prints with the sentence", "बॉक्स केवल प्रश्न 1 और 2 में है" in html)
    check("...and the stored plan is not changed", stored == keep)
except Exception as e:
    check("the printed sheet renders", False, f"{type(e).__name__}: {e}")

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'OK: a worksheet instruction fits its questions'}")
sys.exit(1 if failures else 0)
