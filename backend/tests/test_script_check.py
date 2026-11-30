"""
Stray letters inside Hindi text (backend/app/services/script_check.py, 30 Nov 2026): a Latin letter inside a Hindi word ("बोर्D") or a letter of another
script anywhere ("स्트रॉ") is repaired when the word can be known from the library's vocabulary, and otherwise named in a warning. Latin on its own
(TLM-001, CWPM, 5 cm) is normal. Also an audit: nothing stored today has a stray letter. No database, no model.

    python backend/tests/test_script_check.py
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
from app.services import script_check as sc

failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


V = sc.vocabulary()
print("finding")
check("a Latin letter inside a Hindi word is found: 'बोर्D'", [w for *_, w in sc.stray_words("बोर्D पर लिखें")] == ["बोर्D"])
check("a Korean letter is found: 'स्트रॉ'", [w for *_, w in sc.stray_words("स्트रॉ लेकर")] == ["स्트रॉ"])
check("a Cyrillic letter is found", bool(sc.stray_words("पानीй")))
for ok_text in ("TLM-001 (छड़ियाँ)", "5 cm। ठीक", "CWPM और WCPM", "I Do: बोर्ड पर लिखें", "A / PA / NA", "पेंसिल: 卌 ||", "café", "● ○ → ×"):
    check(f"normal text is left alone: {ok_text!r}", sc.stray_words(ok_text) == [])

print("repairing")
check("'बोर्D पर लिखें' becomes 'बोर्ड पर लिखें' (बोर्ड is the library's word)", sc.repair_text("बोर्D पर लिखें", V)[0] == "बोर्ड पर लिखें")
s, fixed, left = sc.repair_text("स्트रॉ लेकर", V)
check("'स्트रॉ' is not in the vocabulary as स्ट्रॉ: it is left, and named", s == "स्트रॉ लेकर" and left == ["स्트रॉ"] and not fixed)
plan = {"prep_hi": ["पतली छड़ियाँ या स्ट्रॉ लें।", "स्트रॉ लेकर बंडल बाँधें।"]}
rep, warn = sc.check_plan_script(plan)
check("...but when the plan itself has 'स्ट्रॉ' elsewhere, it is repaired from the plan's own words", plan["prep_hi"][1] == "स्ट्रॉ लेकर बंडल बाँधें।" and len(rep) == 1 and not warn, (rep, warn))
check("two stray runs in one word are never guessed", sc._fix_word("बोD्X", V) is None)

print("on the pilot's plans (the review's two catches)")
p = {"classroom_management": {"independent_activities_hi": {"beginner": "बोर्D पर लिखें: 23, 24, ___"}}, "prep_hi": ["TLM-001 (बंडल की छड़ियाँ): स्트रॉ लेकर 10-10 की गड्डी बाँध लें।"],
     "_internal": "बोर्D"}
rep, warn = sc.check_plan_script(p)
check("the Latin D is repaired", p["classroom_management"]["independent_activities_hi"]["beginner"].startswith("बोर्ड पर") and len(rep) == 1, rep)
check("the Korean letter is a warning that names the word and where it is", len(warn) == 1 and "स्트रॉ" in warn[0] and "prep_hi[0]" in warn[0], warn)
check("keys beginning with '_' are not touched", p["_internal"] == "बोर्D")
check("an empty plan: nothing", sc.check_plan_script({}) == ([], []))

print("audit: what is stored has no stray letter")
bad = []
for f in glob.glob(str(ROOT / "db" / "seeds" / "library" / "**" / "*.json"), recursive=True) + glob.glob(str(ROOT / "db" / "seeds" / "sample_plans" / "*.json")):
    try:
        data = json.load(open(f, encoding="utf-8"))
    except Exception:
        continue
    _, w = sc.check_plan_script(copy.deepcopy(data))
    r, _ = sc.check_plan_script(copy.deepcopy(data))
    if w or r:
        bad.append(f"{pathlib.Path(f).name}: {(w or r)[0]}")
check("no library piece or sample plan has a stray letter", not bad, "; ".join(bad[:5]))

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'OK: stray letters inside Hindi are repaired or named'}")
sys.exit(1 if failures else 0)
