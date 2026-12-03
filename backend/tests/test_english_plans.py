"""
English medium, step 2a (1 Dec 2026): an English-medium class's MATHS plan is asked for in English (its own system prompt: rule 5 and the style in
English; the user prompt names the skills in English and says English), is never filled in from the Hindi block library or a Hindi recorded plan,
records its medium, and names any Hindi left in it. Hindi literacy stays Hindi for every class. A Hindi-medium class's prompts are unchanged.
No AI call: a fake model returns a recorded plan.

    python backend/tests/test_english_plans.py --env-file backend/.env
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import asyncio
import contextlib
import copy
import io
import json
import os
import pathlib
import re
import sys
import tempfile
from datetime import date, timedelta
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _scratch                                   # sets the test switches (LIBRARY_FALLBACK=0 among them: turned on below where a test needs the library)
import anthropic
from app.services import plan_service, ai_budget, class_medium
import orchestrate

ROOT = os.path.join(HERE, "..", "..")
SAMPLE = json.load(open(os.path.join(ROOT, "db", "seeds", "sample_plans", "N2.3.2.json"), encoding="utf-8"))
DAY = date(2026, 12, 14)
failures = []


def check(label, ok, extra=""):
    print(f"  {'OK ' if ok else 'FAIL'} {label}{('  ' + str(extra)[:300]) if (extra and not ok) else ''}")
    if not ok:
        failures.append(label)


class Fake:
    def __init__(self, plan):
        self.calls, self.plan = [], plan

    async def create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(self.plan, ensure_ascii=False))], stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=100, output_tokens=100))


def system_text(call):
    return "".join(b["text"] for b in call["system"]) if isinstance(call["system"], list) else call["system"]


print("the prompts (no database)")
hi_sys, en_sys = orchestrate.build_system_prompt("numeracy", cfu=True), orchestrate.build_system_prompt("numeracy", cfu=True, medium="en")
check("Hindi medium: the system prompt is the one it always was (rule 5 in Hindi, the Hindi style)", orchestrate._RULE_5_HI in hi_sys and "HINDI STYLE" in hi_sys and "ENGLISH STYLE" not in hi_sys)
check("English medium: rule 5 says English medium and that the _hi fields are written in English", orchestrate._RULE_5_EN in en_sys and orchestrate._RULE_5_HI not in en_sys)
check("English medium: the English style replaces the Hindi style (and its Hindi tone rules)", "ENGLISH STYLE" in en_sys and "HINDI STYLE" not in en_sys)
check("English medium: the same output format and show-me rules", orchestrate._english_rules(orchestrate._output_schema("numeracy")) in en_sys and orchestrate.CFU_RULES in en_sys)
# 2 Dec, the review of the English plans
check("English medium: every system-prompt swap finds its Hindi-prompt text (and the Hindi prompt keeps it)",
      all(o in hi_sys and o not in en_sys and n in en_sys for o, n in orchestrate._EN_SYSTEM_SWAPS), [o[:40] for o, n in orchestrate._EN_SYSTEM_SWAPS if o not in hi_sys or n not in en_sys])
check("English medium: 'your seats', never 'your place'; the two voices; the carry order; no-printer sheet instructions; other groups only to real work",
      "go back to your seats" in en_sys and "go to your place" not in en_sys and "Tell the children: 'First solve problems 1 to 3" in en_sys
      and "write the small 1 above the tens, THEN add" in en_sys and "Draw a Tens | Ones box in your notebook" in en_sys and "'extension problems'" in en_sys)
check("Hindi medium: none of these English rules", "your seats" not in hi_sys and "small 1 above the tens, THEN" not in hi_sys)

print("the English plan's own wording and sheet checks (no database)")
p = {"rotation_schedule": {"blocks": [{"type": "transition", "script_hi": "Beginners, please take your notebooks to your place. Progressors, come to me."},
                                      {"type": "teach", "teach_group": "beginner", "other_groups_hi": "The group finishes at its own place in the next block.",
                                       "talking_points": {"we_do_hi": "Help children who start from the wrong place. Write 5 in the ones place."}}]},
     "prep_hi": ["Go to your own place."], "_checks": {"x": "to your place"}}
n = plan_service.english_seats(p)
b = p["rotation_schedule"]["blocks"]
check("seats: 'your place' / 'its own place' become 'your seats' / 'their seats'", n == 3 and "to your seats." in b[0]["script_hi"]
      and "at their seats in the next" in b[1]["other_groups_hi"] and p["prep_hi"] == ["Go to your seats."], (n, b, p["prep_hi"]))
check("seats: 'the wrong place', 'the ones place' and the app's own data are left alone", b[1]["talking_points"]["we_do_hi"].endswith("the wrong place. Write 5 in the ones place.")
      and p["_checks"]["x"] == "to your place")
pv = {"t": "Write it in your place value chart. Go to your own place-value work. Then go to your place."}
plan_service.english_seats(pv)
check("seats: 'in your place value chart' is place value, left alone", pv["t"] == "Write it in your place value chart. Go to your own place-value work. Then go to your seats.", pv["t"])
ws = {"worksheets": {"beginner": {"problems": [
    {"number": 1, "problem_hi": "Write the numeral for 3 dots: ● ● ●", "answer": "3"},
    {"number": 2, "problem_hi": "Count the dots and write the numeral: ● ● ● ● ●", "answer": "5"},
    {"number": 3, "problem_hi": "46 + 33 = ___", "answer": "79"},
    {"number": 4, "problem_hi": "51 + 28 = ___", "answer": "79"},
    {"number": 5, "problem_hi": "Which is bigger, 45 or 54?", "answer": "54"},
    {"number": 6, "problem_hi": "Count 13 sticks and 1 more. How many?", "answer": "14"}]}}}
w = plan_service.english_sheet_checks(ws)
check("sheet: 'Write the numeral for 3 dots' names its own answer; 'Count the dots' does not; a comparison is not flagged",
      any("problem 1: the item states its own answer (3)" in x for x in w) and not any("problem 2" in x or "problem 5" in x or "problem 6:" in x for x in w), w)
check("sheet: problems with the same answer are named", any("problems 3, 4 have the same answer (79)" in x for x in w), w)
from app.services import plan_language, hindi_numbers, cfu, english_numbers
check("number names: name() writes what name_re reads", all(english_numbers.has_name(english_numbers.name(k), k) for k in range(0, 1000))
      and english_numbers.name(24) == "twenty-four" and english_numbers.name(105) == "one hundred and five")
with plan_language.using("en"):
    rp = {"rotation_schedule": {"blocks": [{"type": "teach", "teach_group": "progressor", "talking_points": {
        "i_do_hi": "Write on the board: 13. Show 1 ten and 3 ones.", "we_do_hi": "Say 'twenty-four' and the children write 24."}}]},
        "worksheets": {"progressor": {"problems": [{"number": 1, "problem_hi": "Twenty-four = ___", "answer": "24"},
                                                    {"number": 2, "problem_hi": "1 ten and 3 ones = ___", "answer": "13"},
                                                    {"number": 3, "problem_hi": "Write fifty-eight in digits.", "answer": "58"},
                                                    {"number": 4, "problem_hi": "Meena has 2 bundles and 4 sticks. How many?", "answer": "24"}]}}}
    log = hindi_numbers.repair_place_value_repeats(rp)
    pr = rp["worksheets"]["progressor"]["problems"]
    check("repeats (English): a number name or a tens-and-ones problem the lesson used gets a fresh number, the answer with it",
          len(log) == 2 and english_numbers.has_name(pr[0]["problem_hi"], int(pr[0]["answer"])) and pr[0]["problem_hi"][0].isupper()
          and int(pr[0]["answer"]) not in (13, 24, 58) and re.fullmatch(r"\d tens? and \d ones? = ___", pr[1]["problem_hi"]) and pr[1]["answer"] != "13", (log, pr))
    check("repeats (English): a problem the lesson did not use, and a story, are left alone", pr[2]["answer"] == "58" and pr[3]["answer"] == "24")
    blk = {"talking_points": {"i_do_hi": "Make 38 with 3 bundles and 8 loose sticks, and 27 with 2 bundles and 7. The answer is 65."}}
    check("show-me: a sum the lesson worked with sticks (38 and 27, answer 65) counts as a lesson example", ("+", 27, 38) in cfu._avoid_for({}, "beginner", blk)[0])
    og = {"worksheets": {"beginner": {"problems": [{"number": i + 1, "problem_hi": f"{a} + {b} = ___", "answer": str(a + b)} for i, (a, b) in enumerate(((25, 18), (47, 26), (38, 45)))]},
                         "progressor": {"problems": [{"number": 1, "problem_hi": "234 + 158", "answer": "392"}]}},
          "rotation_schedule": {"blocks": [
              {"type": "teach", "teach_group": "beginner", "other_groups_hi": "Progressors: sums like 34 + 25. Proficients: read."},
              {"type": "teach", "teach_group": "progressor", "other_groups_hi": "Beginners, please do extra sums without a carry like 34 + 25 and 52 + 36. Proficients: 189 + 247."}]}}
    ps_log = plan_service.english_other_groups_carry(og)
    bl = og["rotation_schedule"]["blocks"]
    sums = [tuple(map(int, m)) for m in plan_service._SUM_RX.findall(bl[1]["other_groups_hi"].split("Proficients")[0])]
    check("other groups: after their carry lesson, the Beginners get sums that carry ('with a carry'); others and earlier blocks untouched",
          len(ps_log) == 1 and len(sums) == 2 and all(plan_service._carries(a, b) and a + b <= 99 for a, b in sums) and "with a carry" in bl[1]["other_groups_hi"]
          and bl[1]["other_groups_hi"].endswith("Proficients: 189 + 247.") and bl[0]["other_groups_hi"] == "Progressors: sums like 34 + 25. Proficients: read.", (ps_log, bl))
    og["rotation_schedule"]["blocks"][1]["other_groups_hi"] = "Beginners: fast finishers add 34 + 15 and 52 + 23, which have no carry."
    plan_service.english_other_groups_carry(og)
    check("other groups: '... which have no carry' becomes '... which have a carry'", og["rotation_schedule"]["blocks"][1]["other_groups_hi"].endswith("which have a carry."),
          og["rotation_schedule"]["blocks"][1]["other_groups_hi"])
    dp = {"worksheets": {"beginner": {"problems": [{"number": i + 1, "problem_hi": f"{a} + {b} = ___", "answer": str(a + b)} for i, (a, b) in enumerate(((46, 33), (51, 28), (64, 15), (23, 41)))]}}}
    dlog = plan_service.english_duplicate_answers(dp)
    probs = dp["worksheets"]["beginner"]["problems"]
    got = [tuple(map(int, plan_service._SUM_RX.search(x["problem_hi"]).groups())) for x in probs]
    check("same answer: the 2nd and 3rd 79 get new sums of the same shape (ones total 9, no carry), each answer its own",
          len(dlog) == 2 and probs[0]["answer"] == "79" and len({x["answer"] for x in probs}) == 4
          and all(a % 10 + b % 10 == 9 and a % 10 and b % 10 and not any(plan_service._columns(a, b)) and str(a + b) == x["answer"] for (a, b), x in zip(got[:3], probs))
          and got[3] == (23, 41), (dlog, got))
    check("same answer: none left for the warning", not plan_service.english_sheet_checks(dp))
    dq = {"rotation_schedule": {"blocks": [{"type": "teach", "teach_group": "proficient", "talking_points": {"i_do_hi": "Write 47 on the board. The 4 means 40."}}]},
          "worksheets": {"proficient": {"problems": [{"number": 1, "problem_hi": "In 47, what is the value of the 4?", "answer": "40"},
                                                     {"number": 2, "problem_hi": "In 47, how many tens are there?", "answer": "4"},
                                                     {"number": 3, "problem_hi": "In 83, what is the value of the 8?", "answer": "80"}]}}}
    qlog = hindi_numbers.repair_place_value_repeats(dq)
    q1, q2, q3 = dq["worksheets"]["proficient"]["problems"]
    m1 = re.fullmatch(r"In (\d\d), what is the value of the (\d)\?", q1["problem_hi"])
    m2 = re.fullmatch(r"In (\d\d), how many tens are there\?", q2["problem_hi"])
    check("repeats (English): a question about one digit of the lesson's number gets a new number, its digit and its answer",
          len(qlog) == 2 and m1 and m1.group(1) != "47" and m1.group(1)[0] == m1.group(2) and q1["answer"] == str(int(m1.group(2)) * 10)
          and m2 and m2.group(1) != "47" and q2["answer"] == m2.group(1)[0] and q3["problem_hi"] == "In 83, what is the value of the 8?", (qlog, q1, q2))
    # plain −, × and ÷ problems too (the full 45-minute batch, 2 Dec): the same answer twice, and the lesson's own numbers
    sp = {"rotation_schedule": {"blocks": [{"type": "teach", "teach_group": "progressor", "talking_points": {"i_do_hi": "Work out 86 - 51 = 35 on the board.", "we_do_hi": "Do 6 × 7 = 42."}}]},
          "worksheets": {"progressor": {"problems": [{"number": 1, "problem_hi": "52 − 27 = ___", "answer": "25"}, {"number": 2, "problem_hi": "71 − 46 = ___", "answer": "25"},
                                                     {"number": 3, "problem_hi": "86 − 51 = ___", "answer": "35"}, {"number": 4, "problem_hi": "28 ÷ 7 = ___", "answer": "4"},
                                                     {"number": 5, "problem_hi": "20 ÷ 5 = ___", "answer": "4"}, {"number": 6, "problem_hi": "6 × 7 = ___", "answer": "42"}]}}}
    rlog, dlog2 = plan_service.english_plain_repeats(sp), plan_service.english_duplicate_answers(sp)
    pp = sp["worksheets"]["progressor"]["problems"]
    vals = []
    for x in pp:
        m = plan_service._PLAIN_OP.match(x["problem_hi"])
        vals.append((int(m.group(1)), m.group(2), int(m.group(3)), int(x["answer"])))
    check("plain problems: every answer is right after the repairs", all(plan_service._op_value(a, o, b) == v for a, o, b, v in vals), vals)
    check("plain problems: the lesson's 86 − 51 and 6 × 7 are replaced (6 × 7 keeps its table, the 7), with the same borrows",
          vals[2][:3] != (86, "−", 51) and plan_service._borrows(vals[2][0], vals[2][2]) == plan_service._borrows(86, 51)
          and vals[5][2] == 7 and vals[5][0] != 6, (rlog, vals))
    check("plain problems: the 2nd 25 and the 2nd 4 get new numbers (the second division keeps its 5), answers all different",
          len({v for *_, v in vals}) == 6 and vals[0][:3] == (52, "−", 27) and vals[4][2] == 5, (dlog2, vals))
    check("plain problems: the sheet warnings are gone", not hindi_numbers.find_numeric_overlaps(sp) and not any("same answer" in w for w in plan_service.english_sheet_checks(sp)))
    ok_shape = all(plan_service._fresh_same_shape(a, o, b, set(), __import__("random").Random(i)) is not None
                   for i, (a, o, b) in enumerate(((23, "+", 14), (38, "+", 27), (52, "−", 27), (90, "−", 46), (32, "×", 3), (6, "×", 7), (28, "÷", 7), (96, "÷", 4))))
    check("plain problems: a fresh problem of the same shape exists for each kind", ok_shape)
with plan_language.using("hi"):
    check("Hindi: the lesson's unsigned sums are not read (unchanged)", cfu._avoid_for({}, "beginner", blk)[0] == set())
check("state plan note: 'Hindi number names' is said of number names in an English plan",
      plan_service.english_week_note("Hindi number names are irregular for teens — explicit teaching needed.") == "Number names (11 to 19) are irregular for teens — explicit teaching needed."
      and plan_service.english_week_note(None) is None)
check("English medium: the system prompt is fixed text too (cached between plans)", en_sys == orchestrate.build_system_prompt("numeracy", cfu=True, medium="en"))


async def main():
    db = await _scratch.connect()
    levels = {r: (lvl, lvl) for r, lvl in zip(range(1, 10), ["beginner"] * 3 + ["progressor"] * 3 + ["proficient"] * 3)}
    t_en, s_en = await _scratch.make_class(db, levels, grade="grade_2")
    t_hi, s_hi = await _scratch.make_class(db, levels, grade="grade_2")
    real_client, real_check = anthropic.AsyncAnthropic, ai_budget.check
    try:
        await class_medium.set_medium(db, t_en, "en")
        print("an English-medium class: a maths plan")
        fake = Fake(copy.deepcopy(SAMPLE))
        anthropic.AsyncAnthropic = lambda **kw: SimpleNamespace(messages=fake)
        with contextlib.redirect_stdout(io.StringIO()):
            r = await plan_service.generate_dainik_yojana(db, t_en, "N2.3.2", "numeracy", DAY, session_minutes=60, store=False)
        sysp, user = system_text(fake.calls[0]), fake.calls[0]["messages"][0]["content"]
        check("the English system prompt was sent", "ENGLISH STYLE" in sysp and orchestrate._RULE_5_EN in sysp)
        check("the user prompt says English medium and names the skills in English", "## LANGUAGE: ENGLISH MEDIUM" in user and "- Progressors: N2.3.2, " in user
              and not re.search(r"- Progressors: N2\.3\.2, [ऀ-ॿ]", user), user[-700:])
        check("...and its 'Hindi narration' / 'Hindi talking points' / 'transition scripts (Hindi)' say English",
              "English narration" in user and "English talking points" in user and "transition scripts (English)" in user and "Hindi narration" not in user)
        # 2 Dec, the English batch: kit names left in Hindi on the observed sheets, and items such as 'Count 7 pebbles. How many?'
        check("the TLM list gives English names (TLM-001 Bundling sticks, not बंडल की छड़ियाँ)", "- TLM-001: Bundling sticks (" in user and "- TLM-001: बंडल" not in user)
        check("an observed task's kit TLM is asked for by its English name", any("by their Hindi name" in o and "by their English name" in n for o, n in orchestrate._EN_PROMPT_SWAPS))
        check("the no-give-away rule has an English example", "'Count 7 pebbles. How many?'" in user and "'Write the numeral for 3 dots: ● ● ●'" in user)
        check("the show-me rule: a listed wrong answer must fit the question as asked", "one a child could give to THAT question as asked" in user)
        check("the plan records its medium", r["plan"].get("medium") == "en")
        w = r["validation_warnings"]
        check("the Hindi the fake model wrote is named in the warnings (an English plan must not carry it)", any("Hindi in an English-medium plan" in x for x in w), w[:3])
        check("...at most 12 named, then a count", sum("Hindi in an English-medium plan" in x for x in w) <= 13)

        print("an English-medium class: no Hindi filled in (a skill with no English piece)")
        os.environ["LIBRARY_FALLBACK"] = "1"
        from app.services import library_assembler
        real_en, empty_en = library_assembler.ROOT_EN, tempfile.mkdtemp()
        library_assembler.ROOT_EN = pathlib.Path(empty_en)          # an English library with nothing in it (the real one is filled by translate_library.py)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                await plan_service.generate_dainik_yojana(db, t_en, "N2.3.2", "numeracy", DAY + timedelta(days=1), session_minutes=60, source="library", store=False)
            check("a quick plan is refused (no English piece for the skill: never a Hindi one)", False, "a plan was made")
        except plan_service.LibraryPlanUnavailable:
            check("a quick plan is refused (no English piece for the skill: never a Hindi one)", True)

        async def cap(*a, **k):
            raise ai_budget.AICapReached("teacher_daily")
        ai_budget.check = cap
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                await plan_service.generate_dainik_yojana(db, t_en, "N2.3.2", "numeracy", DAY + timedelta(days=2), session_minutes=60, store=False)
            check("at the AI limit: no Hindi quick plan and no Hindi recorded plan, the limit is said", False, "a plan was made")
        except ai_budget.AICapReached:
            check("at the AI limit: no Hindi quick plan and no Hindi recorded plan, the limit is said", True)
        finally:
            ai_budget.check = real_check
            os.environ["LIBRARY_FALLBACK"] = "0"
            library_assembler.ROOT_EN = real_en

        print("Hindi literacy stays Hindi, in every class")
        lit = json.load(open(os.path.join(ROOT, "db", "seeds", "sample_plans", "L2.5.1.json"), encoding="utf-8"))
        prompts = {}
        for who, tid in (("en", t_en), ("hi", t_hi)):
            f = Fake(copy.deepcopy(lit.get("plan", lit)))
            anthropic.AsyncAnthropic = lambda **kw: SimpleNamespace(messages=f)
            with contextlib.redirect_stdout(io.StringIO()):
                rr = await plan_service.generate_dainik_yojana(db, tid, "L2.5.1", "r1_literacy", DAY + timedelta(days=3), session_minutes=60, store=False)
            prompts[who] = (system_text(f.calls[0]), f.calls[0]["messages"][0]["content"], rr["plan"].get("medium"))
        check("an English-medium class's literacy plan: the Hindi system prompt, no English-medium section, no medium key",
              "HINDI STYLE" in prompts["en"][0] and "ENGLISH MEDIUM" not in prompts["en"][1] and prompts["en"][2] is None)
        strip = lambda s: re.sub(r"TST-[0-9A-F]{6}", "SCHOOL", s)
        check("...the same prompts as a Hindi-medium class's (but for the school code)", strip(prompts["en"][0]) == strip(prompts["hi"][0]) and strip(prompts["en"][1]) == strip(prompts["hi"][1]))

        print("2b: the code's own lines in English (a fake model that writes no Hindi: whatever Hindi is left came from the code)")
        dev = re.compile(r"[ऀ-ॿ]+")

        def no_hindi(o):
            if isinstance(o, dict):
                return {k: no_hindi(v) for k, v in o.items()}
            if isinstance(o, list):
                return [no_hindi(v) for v in o]
            return dev.sub("word", o) if isinstance(o, str) else o
        n011 = json.load(open(os.path.join(ROOT, "db", "seeds", "sample_plans", "N0.1.1.json"), encoding="utf-8"))
        made = {}
        for i, (skill, sample, mins) in enumerate((("N2.3.2", SAMPLE, 60), ("N0.1.1", n011, 60), ("N1.2.2", n011, 45))):
            f = Fake(no_hindi(copy.deepcopy(sample.get("plan", sample))))
            anthropic.AsyncAnthropic = lambda **kw: SimpleNamespace(messages=f)
            with contextlib.redirect_stdout(io.StringIO()):
                made[skill] = await plan_service.generate_dainik_yojana(db, t_en, skill, "numeracy", DAY + timedelta(days=10 + i), session_minutes=mins, store=False)
            left = plan_service.hindi_left_in_english(made[skill]["plan"], limit=50)
            check(f"{skill}: no Hindi anywhere a teacher or child reads (materials, 'Why this plan?', reminders, drawn items, notes)", not left, left[:4])
        p011 = made["N0.1.1"]["plan"]
        items = [q for ws in p011["worksheets"].values() for q in ws.get("problems") or [] if isinstance(q, dict) and q.get("item_type")]
        check("drawn items: answers and board lines in English ('box 3', '2 (boxes 1, 4)', 'A' / 'B')", items and all(not dev.search(str(q.get("answer")) + str(q.get("board_hi"))) for q in items)
              and any(re.match(r"(box \d|\d+ \(boxes |[AB]$)", str(q.get("answer"))) for q in items), [(q.get("answer"), q.get("board_hi")) for q in items][:4])
        check("the observation reminders are English", all(x.startswith(("Beginners:", "Progressors:", "Proficients:")) for x in p011["review_prompts"].get("observation_reminders_hi") or []) and p011["review_prompts"].get("observation_reminders_hi"))
        prep = made["N2.3.2"]["plan"]["prep_hi"]
        check("no printer: the materials say so in English, once", sum("No printer:" in x for x in prep) == 1 and not any(dev.search(x) for x in prep), prep)
        res = next(it for it in made["N2.3.2"]["plan"]["explainability"]["items"] if it.get("id") == "resources")
        check("'Why this plan?': the resources item reads in English in its _hi fields too", res["title_hi"] == res["title_en"] and res["body_hi"] == res["body_en"])
        check("the twin step is counted in the plan's checks", made["N2.3.2"]["plan"]["_checks"]["repaired"].get("English twin", 0) >= 2, made["N2.3.2"]["plan"]["_checks"]["repaired"])

        print("2b: the printed sheet of an English-medium plan")
        from app.services.worksheet_service import render_worksheet
        plan_en = made["N1.2.2"]["plan"]
        cmp_item = {"number": 9, "item_type": "compare_boxes", "a": {"s": "●", "count": 3}, "b": {"s": "●", "count": 5}, "ask": "more", "answer": "B", "problem_hi": "Count."}
        en_sheet = {"medium": "en", "worksheets": {"beginner": {"instructions_hi": "Count.", "instructions_en": "Count.", "problems": [cmp_item]}}}
        html = render_worksheet(en_sheet, "beginner", "N1.2.2", "x", "Compare", "numeracy", "2026-12-24")
        check("compare boxes are labelled A and B on an English-medium sheet (its answers say A or B)", 'class="compare-label">A ' in html and 'class="compare-label">B ' in html and 'compare-label">क' not in html)
        from app.services import plan_language, writing_sheets
        with plan_language.using("en"):
            made_cmp = writing_sheets.structure_item({"item_type": "compare_boxes", "a": {"s": "●", "count": 3}, "b": {"s": "●", "count": 5}, "ask": "more", "problem_hi": "Count."})
        check("...and a compare item made for an English-medium plan answers 'B', with A / B on the board line", made_cmp["answer"] == "B" and made_cmp["board_hi"].startswith("A: "), made_cmp)
        hi_plan = copy.deepcopy(plan_en); hi_plan.pop("medium", None)
        for ws in hi_plan["worksheets"].values():
            ws["problems"] = [q for q in ws.get("problems") or [] if not (isinstance(q, dict) and q.get("item_type"))] + [
                {"number": 9, "item_type": "compare_boxes", "a": {"s": "●", "count": 3}, "b": {"s": "●", "count": 5}, "ask": "more", "answer": "ख", "problem_hi": "गिनें।"}]
        html_hi = render_worksheet(hi_plan, "beginner", "N1.2.2", "x", "Compare", "numeracy", "2026-12-24")
        check("...a Hindi plan's sheet still says क and ख", 'compare-label">क ' in html_hi and 'compare-label">ख ' in html_hi)
        fitted = {"instructions_hi": "Write each number in the tens-ones box", "instructions_en": "Write each number in the tens-ones box",
                  "problems": [{"number": 1, "problem_hi": "46", "answer": "46", "show_pv_grid": True}, {"number": 2, "problem_hi": "81 = ___", "answer": "81"}]}
        html_fit = render_worksheet({"medium": "en", "worksheets": {"progressor": fitted}}, "progressor", "N1.2.4", "x", "Tens and ones", "numeracy", "2026-12-24")
        check("the box sentence is printed in English on an English-medium sheet, with an English full stop", "Write each number in the tens-ones box. Only question 1 has the box." in html_fit
              and "बॉक्स केवल" not in html_fit)

        print("a Hindi-medium class's maths plan: nothing new")
        f = Fake(copy.deepcopy(SAMPLE))
        anthropic.AsyncAnthropic = lambda **kw: SimpleNamespace(messages=f)
        with contextlib.redirect_stdout(io.StringIO()):
            rh = await plan_service.generate_dainik_yojana(db, t_hi, "N2.3.2", "numeracy", DAY + timedelta(days=4), session_minutes=60, store=False)
        check("no medium key, no English section, no Hindi-left warning", rh["plan"].get("medium") is None and "ENGLISH MEDIUM" not in f.calls[0]["messages"][0]["content"]
              and not any("English-medium" in x for x in rh["validation_warnings"]))
    finally:
        anthropic.AsyncAnthropic, ai_budget.check = real_client, real_check
        await _scratch.remove_class(db, t_en, s_en)
        await _scratch.remove_class(db, t_hi, s_hi)
        await db.close()


asyncio.run(main())
print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'ALL OK'}")
sys.exit(1 if failures else 0)
