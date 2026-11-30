"""
The plan's materials list is tidied by code (backend/app/services/prep_tidy.py, 30 Nov 2026): no "copy the worksheet" without a printer, the everyday things
said once, and two lines that say the same thing merged. The lists are the real ones of the pilot's 26 Nov quick plan (N1.2.4) and an AI plan. No database, no model.

    python backend/tests/test_prep_tidy.py
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts")]
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
from app.services.prep_tidy import tidy_prep, tidy_plan_prep, NO_PRINTER_LINE, BASICS_LINE

failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


QUICK_26NOV = ['दस-दस छड़ियों के 5 बंडल और 9 खुली छड़ियाँ तैयार रखें।', 'बोर्ड पर दहाई-इकाई का बॉक्स बनाएँ।', 'हर बच्चे के लिए वर्कशीट की एक प्रति रखें।',
               '10-10 छड़ियों के 5 बंडल और 9 खुली छड़ियाँ (दिखाने के लिए)', 'बोर्ड पर दहाई-इकाई का बॉक्स पहले से बना लें',
               'बोर्ड पर सैकड़ा, दहाई और इकाई के तीन बॉक्स पहले से बनाकर रखें।', 'चॉक और बोर्ड', 'डिब्बों में संख्याएँ लिखने और बदलने के लिए डस्टर',
               'हर बच्चे के लिए एक स्लेट या कॉपी', 'बोर्ड और चॉक', 'हर बच्चे के लिए एक कॉपी या स्लेट',
               'हर दो बच्चों के लिए 9 बंडल (10-10 तीलियों के) और 9 खुली तीलियाँ (जहाँ तीलियाँ हों)', 'हर बच्चे के लिए एक कॉपी और पेंसिल (या स्लेट)',
               'उत्तर जाँचने के लिए एक कागज़ पर लिखी उत्तर-सूची, जो समूह के मॉनिटर के पास रहे']
AI_29NOV = ['TLM-001 (बंडल की छड़ियाँ): कक्षा से पहले पतली छड़ियाँ लेकर 10-10 की गड्डी रबर बैंड से बाँध लें। शिक्षक के लिए 9 गड्डी और 9 खुली छड़ियाँ (99 छड़ियाँ) रखें।',
            'TLM-007 (फ्लैश कार्ड): कार्ड-स्टॉक को ताश के पत्ते के आकार में काटें। सामने अंक 1 से 9 लिखें और पीछे उतने बिंदु बनाएँ (9 कार्ड)।',
            'बोर्ड पर दहाई-इकाई का बॉक्स बना लें और बोर्ड के एक कोने में संख्या चार्ट 1-100 (TLM-002) लगा लें।',
            'प्रिंटर नहीं है: तीनों वर्कशीट के सवाल बोर्ड पर लिख दें या बच्चों को कॉपी में उतारने के लिए बोलकर बताएँ।']

print("the pilot's 26 Nov quick plan, no printer")
out, log = tidy_prep(QUICK_26NOV, has_printer=False)
check("14 lines become 8", len(out) == 8, out)
check("'a copy of the worksheet for each child' is gone", not any("प्रति" in l for l in out))
check("...and one line says the questions go on the board", out.count(NO_PRINTER_LINE) == 1)
check("the board, chalk, slates and notebooks are said once, at the end", out[-1] == BASICS_LINE and not any(l in out for l in ("चॉक और बोर्ड", "बोर्ड और चॉक", "हर बच्चे के लिए एक कॉपी या स्लेट")))
check("the teacher's 5 bundles + 9 loose sticks appear once (the longer wording kept)", sum("5 बंडल" in l for l in out) == 1 and "10-10 छड़ियों के 5 बंडल और 9 खुली छड़ियाँ (दिखाने के लिए)" in out)
check("the pair kit (9 bundles + 9 loose) is NOT merged with the teacher's kit: different numbers", any(l.startswith("हर दो बच्चों के लिए 9 बंडल") for l in out))
check("the tens-ones box appears once; the hundreds-tens-ones box is a different thing and stays", sum("दहाई-इकाई का बॉक्स" in l for l in out) == 1 and any("सैकड़ा, दहाई और इकाई" in l for l in out))
check("a line with a thing of its own (the duster for changing the numbers, the answer list) stays", any("डिब्बों में" in l for l in out) and any("उत्तर-सूची" in l for l in out))
check("every change is logged", len(log) == 9, log)

print("with a printer")
out_p, _ = tidy_prep(QUICK_26NOV, has_printer=True)
check("the worksheet copies stay, and no 'no printer' line is added", any("प्रति" in l for l in out_p) and NO_PRINTER_LINE not in out_p)

print("an AI plan that is already tidy")
out_ai, log_ai = tidy_prep(AI_29NOV, has_printer=False)
check("is left exactly as it was (its own 'no printer' line counts)", out_ai == AI_29NOV and not log_ai, log_ai)
out_add, log_add = tidy_prep(AI_29NOV[:3], has_printer=False)
check("one without a 'no printer' line gets it", out_add[-1] == NO_PRINTER_LINE and len(out_add) == 4)
check("a plan with no worksheets gets no 'no printer' line", NO_PRINTER_LINE not in tidy_prep(AI_29NOV[:3], has_printer=False, has_worksheets=False)[0])

print("on a plan, and odd input")
plan = {"prep_hi": list(QUICK_26NOV), "worksheets": {"beginner": {}}}
check("tidy_plan_prep works in place", tidy_plan_prep(plan, False) and len(plan["prep_hi"]) == 8)
check("nothing to tidy: no crash", tidy_plan_prep({}, False) == [] and tidy_prep([None, "", 3], False, has_worksheets=False) == ([], []))

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'OK: the materials list is said once, and fits a class with no printer'}")
sys.exit(1 if failures else 0)
