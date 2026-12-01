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
import re
import sys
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
check("English medium: the same output format and show-me rules", orchestrate._output_schema("numeracy") in en_sys and orchestrate.CFU_RULES in en_sys)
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
        check("the plan records its medium", r["plan"].get("medium") == "en")
        w = r["validation_warnings"]
        check("the Hindi the fake model wrote is named in the warnings (an English plan must not carry it)", any("Hindi in an English-medium plan" in x for x in w), w[:3])
        check("...at most 12 named, then a count", sum("Hindi in an English-medium plan" in x for x in w) <= 13)

        print("an English-medium class: no Hindi filled in")
        os.environ["LIBRARY_FALLBACK"] = "1"
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                await plan_service.generate_dainik_yojana(db, t_en, "N2.3.2", "numeracy", DAY + timedelta(days=1), session_minutes=60, source="library", store=False)
            check("a quick plan is refused (the block library is Hindi until it is translated)", False, "a plan was made")
        except plan_service.LibraryPlanUnavailable:
            check("a quick plan is refused (the block library is Hindi until it is translated)", True)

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
