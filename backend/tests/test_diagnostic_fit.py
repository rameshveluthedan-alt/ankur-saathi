"""
A worksheet question labelled with a mistake must be able to show that mistake (30 Nov 2026: the pilot's N1.2.3 plans labelled 48 and 81 as the teen-number
mistake N1.2.3-M2, and neither sheet had a number from 11 to 19). backend/app/services/diagnostic_fit.py clears such a label; the question stays. Also an audit:
the recorded sample plans and the block library must already pass. No database, no model.

    python backend/tests/test_diagnostic_fit.py
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import glob
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts")]
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
from app.services import diagnostic_fit as df

failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


Q = lambda text, answer, mid=None: {"number": 1, "problem_hi": text, "answer": answer, "diagnostic_for_misconception": mid}

print("the teen-number mistake (N1.2.3-M2) needs 11 to 19")
check("'अड़तालीस लिखिए' = 48 cannot show it (the 26 Nov plan)", df.fits(Q("अड़तालीस लिखिए: ___", "48"), "N1.2.3-M2") is False)
check("'इक्यासी' = 81 cannot show it (the 29 Nov plan)", df.fits(Q("इक्यासी : ___", "81"), "N1.2.3-M2") is False)
check("'सत्रह लिखिए' = 17 can (the number word is read too)", df.fits(Q("सत्रह लिखिए: ___", "17"), "N1.2.3-M2") is True)
check("'उन्नीस' with no answer written can (the words alone)", df.fits(Q("उन्नीस लिखिए", ""), "N1.2.3-M2") is True)

print("digit reversal (N1.2.3-M1) and swapped tens and ones (N1.2.4-M2) need two different, non-zero digits")
for text, ans, ok in (("तेईस लिखिए", "23", True), ("तैंतीस", "33", False), ("बीस लिखिए", "20", False), ("सत्रह", "17", True)):
    check(f"{ans}: {'can' if ok else 'cannot'}", df.fits(Q(text, ans), "N1.2.3-M1") is ok)
check("'63 = ___ दहाई ___ इकाई' answered '6 दहाई, 3 इकाई' can show N1.2.4-M2", df.fits(Q("63 = ___ दहाई ___ इकाई", "6 दहाई, 3 इकाई"), "N1.2.4-M2") is True)
check("'उनचास में दहाई ___ इकाई ___' answered 'दहाई 4, इकाई 9' is read as 49", 49 in df.numbers_of(Q("उनचास में दहाई का अंक ___ और इकाई का अंक ___", "दहाई 4, इकाई 9")))

print("zero in the tens place (N2.2.2-M1)")
check("'चार सौ छह' = 406 can", df.fits(Q("चार सौ छह अंकों में लिखें: ___", "406"), "N2.2.2-M1") is True)
check("'905 = ___ + ___ + ___' answered '900 + 0 + 5' can", df.fits(Q("905 = ___ + ___ + ___", "900 + 0 + 5"), "N2.2.2-M1") is True)
check("352 cannot", df.fits(Q("352 = ___ + ___ + ___", "300 + 50 + 2"), "N2.2.2-M1") is False)

print("carrying and borrowing")
check("36 + 27 carries: can show N2.3.2-M1", df.fits(Q("36 + 27", "63"), "N2.3.2-M1") is True)
check("34 + 25 does not carry: cannot", df.fits(Q("34 + 25 = ___", "59"), "N2.3.2-M1") is False)
check("42 - 17 borrows: can show N2.3.4-M1", df.fits(Q("42 - 17 = ___", "25"), "N2.3.4-M1") is True)
check("48 - 23 does not borrow: cannot show N2.3.4-M1, CAN show 'borrows when not needed' (M3)", df.fits(Q("48 - 23 = ___", "25"), "N2.3.4-M1") is False and df.fits(Q("48 - 23 = ___", "25"), "N2.3.4-M3") is True)
check("58 + 67 carries twice: can show N3.3.1-M1; 36 + 27 cannot", df.fits(Q("58 + 67 = ___", "125"), "N3.3.1-M1") is True and df.fits(Q("36 + 27 = ___", "63"), "N3.3.1-M1") is False)
check("23 x 4 carries: can show N3.3.4-M1; 21 x 4 cannot", df.fits(Q("23 × 4 = ___", "92"), "N3.3.4-M1") is True and df.fits(Q("21 × 4 = ___", "84"), "N3.3.4-M1") is False)
check("25 ÷ 4 has a remainder: can show N3.3.5-M2; 24 ÷ 4 cannot", df.fits(Q("25 ÷ 4 = ___", "6 शेष 1"), "N3.3.5-M2") is True and df.fits(Q("24 ÷ 4 = ___", "6"), "N3.3.5-M2") is False)

print("what is never judged")
check("a word problem for a carry mistake: cannot tell (None), so the label stays", df.fits(Q("राम के पास 36 आम हैं और श्याम के पास 27। कुल कितने?", "63"), "N2.3.2-M1") is None)
check("a mistake with no rule: None", df.fits(Q("36 + 27", "63"), "N2.3.5-M1") is None)
check("a literacy mistake: None", df.fits(Q("क", "क"), "L1.3.2-M1") is None)

print("on a plan")
plan = {"worksheets": {"progressor": {"problems": [Q("बीस लिखिए: ___", "20"), Q("तेईस लिखिए: ___", "23", "N1.2.3-M1"), Q("अड़तालीस लिखिए: ___", "48", "N1.2.3-M2"), Q("अड़तीस लिखिए: ___", "38")]}}}
log = df.check_diagnostic_fit(plan)
probs = plan["worksheets"]["progressor"]["problems"]
check("the 26 Nov sheet: 48's label is cleared, 23's is kept, every question stays", len(log) == 1 and probs[2]["diagnostic_for_misconception"] is None and probs[1]["diagnostic_for_misconception"] == "N1.2.3-M1" and len(probs) == 4, log)
check("...and the warning says no question can show the teen-number mistake", any("N1.2.3-M2" in w for w in df.missing_diagnostics(plan, {"progressor": ["N1.2.3-M1", "N1.2.3-M2"]})))
check("...but not the reversal one, which 23 can show", not any("N1.2.3-M1" in w for w in df.missing_diagnostics(plan, {"progressor": ["N1.2.3-M1", "N1.2.3-M2"]})))
check("an empty or odd plan does not crash", df.check_diagnostic_fit({}) == [] and df.check_diagnostic_fit({"worksheets": {"x": None, "y": {"problems": [None, "a"]}}}) == [])

print("audit: what is stored already passes")
bad = []
for f in glob.glob(str(ROOT / "db" / "seeds" / "sample_plans" / "*.json")) + glob.glob(str(ROOT / "db" / "seeds" / "library" / "**" / "*.json"), recursive=True):
    try:
        data = json.load(open(f, encoding="utf-8"))
    except Exception:
        continue
    stack = [data]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            for p in x.get("problems") or [] if isinstance(x.get("problems"), list) else []:
                if isinstance(p, dict) and isinstance(p.get("diagnostic_for_misconception"), str) and df.fits(p, p["diagnostic_for_misconception"]) is False:
                    bad.append(f"{pathlib.Path(f).name}: {p.get('problem_hi')!r} = {p.get('answer')!r} as {p['diagnostic_for_misconception']}")
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)
check("no labelled question in the sample plans or the block library fails its rule", not bad, "; ".join(bad[:5]))

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'OK: a labelled question can show its mistake, or the label goes'}")
sys.exit(1 if failures else 0)
