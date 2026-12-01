"""
Dots in fives (backend/app/services/dot_groups.py, 1 Dec 2026): a row of six or more of the same dot is split into groups of five with a wide gap
that the printed sheet keeps; the number of dots never changes; patterns, answers and drawn items are left alone. Also the library audit and the
printed sheet. No database, no model.

    python backend/tests/test_dot_groups.py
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
from app.services import dot_groups as dg

failures = []
G = dg.GAP


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail!r}"))
    if not ok:
        failures.append(name)


print("grouping")
check("the pilot's row of 8 (spaced): 5 + 3", dg.group_text("• • • • • • • •  → ___") == f"• • • • •{G}• • •  → ___", dg.group_text("• • • • • • • •  → ___"))
check("12 unspaced: 5 + 5 + 2", dg.group_text("क: ●●●●●●●●●●●●") == f"क: ●●●●●{G}●●●●●{G}●●")
check("exactly 10: 5 + 5", dg.group_text("○ ○ ○ ○ ○ ○ ○ ○ ○ ○") == f"○ ○ ○ ○ ○{G}○ ○ ○ ○ ○")
check("6: 5 + 1", dg.group_text("●●●●●●") == f"●●●●●{G}●")
for s in ("● ● ● ● ●", "●●●", "● ○ ● ○ ● ○ ● ○", "• 34\n• 57\n• 80", "बिंदु गिनें", "A / PA / NA"):
    check(f"left alone: {s!r}", dg.group_text(s) == s)
check("two rows in one text, each grouped: 'क: ●×11 | ख: ●×8'",
      dg.group_text("क: ●●●●●●●●●●●   |   ख: ●●●●●●●●") == f"क: ●●●●●{G}●●●●●{G}●   |   ख: ●●●●●{G}●●●")
for s in ("• • • • • • • •", "●" * 17, "○ ○ ○ ○ ○ ○ ○"):
    new = dg.group_text(s)
    check(f"the number of dots is the same ({len(s.replace(' ', ''))})", new.count(s[0]) == s.count(s[0]))
    check(f"a second pass changes nothing ({len(s.replace(' ', ''))})", dg.group_text(new) == new)
check("a row already in fives with ordinary spaces is regrouped the same way", dg.group_text("●●●●●  ●●●") == f"●●●●●{G}●●●")

print("a plan")
plan = {"worksheets": {"beginner": {"instructions_hi": "बिंदु गिनें।", "problems": [
    {"number": 1, "problem_hi": "• • • • • • •  → ___", "answer": "7"},
    {"number": 2, "problem_hi": "x", "answer": "●●●●●●"},
    {"number": 3, "item_type": "symbol_grid", "problem_hi": "●●●●●●●", "grid": ["●", "●"]}]}},
        "rotation_schedule": {"blocks": [{"cfu": [{"question_hi": "बोर्ड पर 7 गोले बनाएँ: ○ ○ ○ ○ ○ ○ ○। कितने हैं?"}]}]},
        "_internal": "●●●●●●●"}
log = dg.group_dots(plan)
b = plan["worksheets"]["beginner"]["problems"]
check("a question is grouped", b[0]["problem_hi"] == f"• • • • •{G}• •  → ___")
check("a show-me question on the board is grouped", plan["rotation_schedule"]["blocks"][0]["cfu"][0]["question_hi"].startswith(f"बोर्ड पर 7 गोले बनाएँ: ○ ○ ○ ○ ○{G}○ ○।"))
check("an answer is not touched", b[1]["answer"] == "●●●●●●")
check("a drawn item (item_type) is not touched", b[2]["problem_hi"] == "●●●●●●●" and b[2]["grid"] == ["●", "●"])
check("keys beginning with '_' are not touched", plan["_internal"] == "●●●●●●●")
check("one log line per text changed", len(log) == 2, log)
check("a second pass: nothing", dg.group_dots(plan) == [])

print("audit: the library and the sample plans")
changed, rows_left = 0, []
for f in glob.glob(str(ROOT / "db" / "seeds" / "library" / "*" / "*.json")) + glob.glob(str(ROOT / "db" / "seeds" / "sample_plans" / "*.json")):
    d = copy.deepcopy(json.load(open(f, encoding="utf-8")))
    changed += bool(dg.group_dots(d))
    for m in dg._RUN.finditer(json.dumps(d, ensure_ascii=False)):
        if m.group().count(m.group(1)) >= dg.MIN_RUN:
            rows_left.append(pathlib.Path(f).name)
print(f"   {changed} files with a row grouped")
check("the known rows are found (the N0.2.4, N0.2.2 and N1.2.2 pieces among them: 10 or more files)", changed >= 10, changed)
check("after grouping, no row of 6+ is left anywhere in the stored texts (the compare boxes' board lines too)", not rows_left, rows_left[:5])

print("the compare boxes (a drawn item)")
from app.services import writing_sheets
item = writing_sheets.structure_item({"number": 1, "item_type": "compare_boxes", "a": {"s": "●", "count": 11}, "b": {"s": "★", "count": 8}, "ask": "more",
                                      "problem_hi": "दोनों डिब्बों के गोले गिनें।"}) if hasattr(writing_sheets, "structure_item") else None
check("the board line the code writes is in fives", item is not None and item["board_hi"] == f"क: ●●●●●{G}●●●●●{G}●   |   ख: ★★★★★{G}★★★", item and item.get("board_hi"))
stored_item = {"number": 1, "item_type": "compare_boxes", "a": {"s": "●", "count": 8}, "b": {"s": "●", "count": 3}, "ask": "more", "answer": "क",
               "problem_hi": "गिनें।", "board_hi": "क: ●●●●●●●●   |   ख: ●●●"}
dg.group_dots({"problems": [stored_item]})
check("a stored item's board line is grouped, its counts are not touched", stored_item["board_hi"] == f"क: ●●●●●{G}●●●   |   ख: ●●●" and stored_item["a"] == {"s": "●", "count": 8})

print("the printed sheet")
try:
    from app.services.worksheet_service import render_worksheet
    stored = {"worksheets": {"beginner": {"instructions_hi": "बिंदु गिनें और अंक लिखें।", "instructions_en": "Count.",
                                          "problems": [{"number": 1, "problem_hi": "● ● ● ● ● ● ● ● गिनकर अंक लिखें: ___", "answer": "8", "row_type": "plain"}]}}}
    keep = copy.deepcopy(stored)
    html = render_worksheet(stored, "beginner", "N0.2.4", "गिनती", "Counting", "numeracy", "2026-12-01")
    check("a plan stored earlier prints its dots in fives", f"● ● ● ● ●{G}● ● ●" in html)
    check("...and the stored plan is not changed", stored == keep)
    boxes = {"worksheets": {"beginner": {"instructions_hi": "गिनें।", "problems": [dict(stored_item, board_hi="x")]}}}
    html = render_worksheet(boxes, "beginner", "N1.2.2", "तुलना", "Compare", "numeracy", "2026-12-01")
    check("the printed compare box puts a wide gap after the fifth symbol", "● ● ● ● ●&emsp;&emsp;● ● ●" in html.replace(" ", "&emsp;"), html[html.find("compare-items"):][:160])
except Exception as e:
    check("the printed sheet renders", False, f"{type(e).__name__}: {e}")

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'OK: rows of dots are drawn in fives'}")
sys.exit(1 if failures else 0)
