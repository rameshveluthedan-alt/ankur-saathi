"""
The teacher marks the worksheets herself (handover item 25): the OPTIONAL way beside the photo. Problem by problem (right / wrong / blank); for a wrong answer the mistake
from the skill's own list, 'copied' (the child copied the question wrongly: left out of the score and the patterns), or none. Built by the SAME code as a photo's results, so
the score, the level, the mistake patterns, the day's evidence and the "who is done" count work as usual. No AI is called, nothing is metered.

    cd backend && AUTH_MODE=off python tests/test_mark_sheets.py --env-file .env
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

import asyncio
import json
import os
import sys
from datetime import date

os.environ.setdefault("AUTH_MODE", "off")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "prompts"))
import _scratch
from fastapi.testclient import TestClient
from app.main import app

TODAY = date.today()
failures = []


def check(label, ok, extra=""):
    print(f"  {'OK ' if ok else 'FAIL'} {label}{('  ' + str(extra)) if (extra and not ok) else ''}")
    if not ok:
        failures.append(label)


def sheet(n_core=3, extras=1, kind=None, practice=False):
    probs = [{"number": i, "problem_hi": f"{40 + i} + {20 + i} = ___", "answer": str(60 + 2 * i)} for i in range(1, n_core + extras + 1)]
    ws = {"required_count": n_core, "problems": probs}
    if kind:
        ws["sheet_kind"] = kind
    if practice:
        ws["practice"] = True
    return ws


async def main():
    db = await _scratch.connect()
    levels = {1: "beginner", 2: "progressor", 3: "progressor", 4: "progressor", 5: "progressor", 6: "proficient"}
    teacher_id, school = await _scratch.make_class(db, {r: (lv, lv) for r, lv in levels.items()}, grade="grade_2")
    snap = {"beginner": {"count": 1, "rolls": [1], "target": "N2.3.1"}, "progressor": {"count": 4, "rolls": [2, 3, 4, 5], "target": "N2.3.2"},
            "proficient": {"count": 1, "rolls": [6], "target": "N3.3.1"}}
    mist = [r["id"] for r in await db.fetch("SELECT id FROM misconceptions WHERE competency_id = 'N2.3.2' ORDER BY sort_order")]
    other = [r["id"] for r in await db.fetch("SELECT id FROM misconceptions WHERE competency_id <> 'N2.3.2' ORDER BY id LIMIT 1")]
    assert len(mist) >= 2 and other, "the knowledge base has no mistakes for N2.3.2 / another skill"

    async def put_plan(worksheets):
        await db.execute("DELETE FROM daily_plans WHERE teacher_id = $1", teacher_id)
        await db.execute("""INSERT INTO daily_plans (teacher_id, plan_date, domain_id, selected_competency_id, plan_content, explainability, groups_snapshot, generation_time_ms, claude_model)
                            VALUES ($1, $2, 'numeracy', 'N2.3.2', $3, '{}'::jsonb, $4, 0, 'test')""", teacher_id, TODAY, json.dumps({"worksheets": worksheets}), json.dumps(snap))

    ev_rows = lambda roll: db.fetch("""SELECT e.status, e.channel, e.confidence, e.evidence_data, e.detected_misconception_ids FROM assessment_evidence e JOIN children c ON c.id = e.child_id
                                       WHERE c.teacher_id = $1 AND c.roll_number = $2 AND e.session_date = $3""", teacher_id, roll, TODAY)
    try:
        await put_plan({"progressor": sheet()})
        with TestClient(app) as c:
            def mark(children, **kw):
                body = {"teacher_id": teacher_id, "session_date": str(TODAY), "domain_id": "numeracy", "competency_id": "N2.3.2", "worksheet_level": "progressor", "children": children, **kw}
                return c.post("/api/review/mark-sheets", json=body)
            P = lambda *rs: [{"number": i + 1, "result": r[0], **({"mistake": r[1]} if len(r) > 1 else {})} for i, r in enumerate(rs)]
            R, W, B = ("right",), ("wrong",), ("blank",)

            print("the mistakes list")
            j = c.get("/api/review/mistakes/N2.3.2").json()
            check("the skill's own mistakes, in the knowledge base's order, with Hindi and English names", [m["id"] for m in j["mistakes"]] == mist and all(m["name_hi"] or m["name_en"] for m in j["mistakes"]), j)

            print("\nall right")
            r = mark([{"roll_number": 2, "problems": P(R, R, R)}])
            j = r.json()
            check("a sheet with every core problem right: scored 100%, not a photo (no AI), nothing left out", r.status_code == 200 and j["per_child"][0]["accuracy"] == 1.0 and j["children_analysed"] == 1, r.text[:200])
            ev = await ev_rows(2)
            d = json.loads(ev[0]["evidence_data"]) if isinstance(ev[0]["evidence_data"], str) else ev[0]["evidence_data"]
            check("...stored as the day's written-sheet evidence (so Progress, the class summary and tomorrow's plan read it as usual), marked as the teacher's", len(ev) == 1 and ev[0]["channel"] == "written_photo" and d.get("marked_by") == "teacher", (len(ev), ev[0]["channel"] if ev else None))
            check("...and its level is given (achieved)", ev[0]["status"] == "achieved", ev[0]["status"])
            cov = c.get(f"/api/review/coverage/{teacher_id}/{TODAY}/numeracy/progressor?channel=photo").json()
            check("...and the child counts as DONE in the group's coverage", 2 in cov["analysed_rolls"] and 2 not in cov["pending_rolls"], cov["analysed_rolls"])

            print("\na wrong answer with a mistake from the skill's list")
            r = mark([{"roll_number": 3, "problems": P(R, (("wrong", mist[0])), (("wrong", mist[0])))}]); j = r.json()
            check("two wrong with the same mistake: 1 of 3, and the mistake is found (2 occurrences)", r.status_code == 200 and j["per_child"][0]["accuracy"] == round(1 / 3, 3) and j["per_child"][0]["misconceptions"] == [mist[0]]
                  and j["misconceptions_detected"][0]["total_occurrences"] == 2, r.text[:300])
            check("...with its name for the screen", j["misconception_names"].get(mist[0]) is not None)
            ev = await ev_rows(3)
            check("...the child's evidence carries the mistake", ev[0]["detected_misconception_ids"] == [mist[0]], ev[0]["detected_misconception_ids"])
            ccs = await db.fetchval("""SELECT active_misconception_ids FROM child_competency_status s JOIN children c ON c.id = s.child_id WHERE c.teacher_id = $1 AND c.roll_number = 3 AND s.competency_id = 'N2.3.2'""", teacher_id)
            check("...and the child's status (what tomorrow's re-teach reads)", ccs == [mist[0]], ccs)

            print("\na careless slip, and a problem copied wrongly")
            r = mark([{"roll_number": 4, "problems": P(R, W, (("wrong", "copied")))}]); j = r.json()
            check("one wrong with no mistake named (a slip) counts as wrong and makes no mistake pattern", j["per_child"][0]["misconceptions"] == [] and j["per_child"][0]["assessed_problems"] == 2, j["per_child"][0])
            check("...a problem copied wrongly is LEFT OUT of the score (1 of 2 is right) and counted as a copy error", j["per_child"][0]["accuracy"] == 0.5 and j["copy_errors_excluded"] == 1, (j["per_child"][0]["accuracy"], j["copy_errors_excluded"]))

            print("\nblank problems")
            r = mark([{"roll_number": 5, "problems": P(R, R, B) + [{"number": 4, "result": "blank"}]}]); j = r.json()
            check("a blank CORE problem counts as not right (2 of 3); a blank extra is skipped", j["per_child"][0]["accuracy"] == round(2 / 3, 3), j["per_child"][0])
            r = mark([{"roll_number": 5, "problems": P(R, R, R) + [{"number": 4, "result": "wrong"}]}]); j = r.json()
            check("a wrong EXTRA never lowers the result, and is reported beside it (1 tried, 0 right)", j["per_child"][0]["accuracy"] == 1.0 and (j["per_child"][0]["extras_attempted"], j["per_child"][0]["extras_correct"]) == (1, 0), j["per_child"][0])
            r = mark([{"roll_number": 5, "problems": P(R, W, B) + [{"number": 4, "result": "right"}]}]); j = r.json()
            check("core only (26 Nov): 1 of 3 core with the extra right is 33%, NOT lifted to 2 of 4 = 50%; the extra is reported (1 tried, 1 right)",
                  j["per_child"][0]["accuracy"] == round(1 / 3, 3) and (j["per_child"][0]["extras_attempted"], j["per_child"][0]["extras_correct"]) == (1, 1), j["per_child"][0])

            print("\nmarking again replaces the day's result")
            mark([{"roll_number": 2, "problems": P(W, W, W)}])
            ev = await ev_rows(2)
            check("one row for the child and day, now with the new result (0 of 3: not achieved)", len(ev) == 1 and ev[0]["status"] == "not_achieved", [(e["status"]) for e in ev])

            print("\nwhat is refused")
            r = mark([{"roll_number": 2, "problems": P(R, R)}])
            check("a core problem not marked: 400, saying which", r.status_code == 400 and "missing 3" in r.text, r.text[:200])
            r = mark([{"roll_number": 2, "problems": P(R, R, (("wrong", other[0])))}])
            check("a mistake of ANOTHER skill: 400", r.status_code == 400 and "not a mistake of this group's skill" in r.text, r.text[:200])
            r = mark([{"roll_number": 2, "problems": P(R, R, R) + [{"number": 9, "result": "right"}]}])
            check("a problem that is not on the sheet: 400", r.status_code == 400, r.text[:200])
            r = mark([{"roll_number": 2, "problems": [{"number": 1, "result": "maybe"}]}])
            check("a result that is not right / wrong / blank: 422", r.status_code == 422)
            r = mark([])
            check("no children: 422", r.status_code == 422)
            j = mark([{"roll_number": 99, "problems": P(R, R, R)}]).json()
            check("a roll number that is not in the class is reported, never scored", j["unknown_rolls"] == [99] and j["children_analysed"] == 0, j)

            print("\nsheets that are not marked problem by problem")
            await put_plan({"progressor": sheet(kind="writing")})
            r = mark([{"roll_number": 2, "problems": P(R, R, R)}])
            check("a writing sheet: 404 'use the photo way'", r.status_code == 404 and "photo" in r.text, r.text[:200])
            await put_plan({"progressor": sheet(practice=True, kind="observed")})
            r = mark([{"roll_number": 2, "problems": P(R, R, R)}])
            check("a practice sheet (checked by watching): 404, nothing recorded", r.status_code == 404, r.text[:200])
            await db.execute("DELETE FROM daily_plans WHERE teacher_id = $1", teacher_id)
            r = mark([{"roll_number": 2, "problems": P(R, R, R)}])
            check("no plan for today: 404", r.status_code == 404)

            print("\nno AI was involved")
            n = await db.fetchval("SELECT count(*) FROM ai_usage WHERE teacher_id = $1", teacher_id)
            check("nothing was metered for this teacher", n == 0, n)
    finally:
        await db.execute("DELETE FROM assessment_evidence WHERE teacher_id = $1", teacher_id)
        await db.execute("DELETE FROM daily_plans WHERE teacher_id = $1", teacher_id)
        await db.execute("DELETE FROM review_analyses WHERE teacher_id = $1", teacher_id)
        await _scratch.remove_class(db, teacher_id, school)
        await db.close()
    if failures:
        print(f"\n{len(failures)} FAILED")
        sys.exit(1)
    print("\nALL PASSED")


asyncio.run(main())
