"""
Writing skills get WRITING worksheets (backend/app/services/writing_sheets.py, 12 Nov 2026): a composition sheet (one task on the You Do's topic, a checklist,
short items on the parts), a dictation sheet (numbered blank lines; the sentences only in the teacher's plan), a formation sheet (no passage). The photo
analysis marks a composition against its checklist and a dictation word by word; a writing task weighs as many points as its checklist has items.
The AI is a fake: no paid call.

    cd backend && AUTH_MODE=off python tests/test_writing_sheets.py --env-file .env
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
import sys
from datetime import date
from types import SimpleNamespace as NS

os.environ.setdefault("AUTH_MODE", "off")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "prompts"))
import _scratch
import anthropic
import hindi_style
from app.services import plan_service, writing_sheets as W
from app.services.worksheet_service import render_worksheet
from vision_analysis import build_vision_prompt, rescore

TODAY = date.today()
failures = []
# the L2.7.2 plan as it was recorded before 14 Nov (old shape: comprehension sheets): kept as a fixture, since the recorded plan is now the new one
SAMPLE = json.load(open(os.path.join(HERE, "fixtures", "L2.7.2_recorded_before_141126.json"), encoding="utf-8"))
SKILLS = {"beginner": "L2.7.1", "progressor": "L2.7.2", "proficient": "L3.7.1"}
SENTENCES = ["मोहन ने किताब पढ़ी।", "चिड़िया पेड़ पर बैठी है।", "हम मेले में गए।", "दीदी ने खीर बनाई।"]


def check(label, ok, extra=""):
    print(f"  {'OK ' if ok else 'FAIL'} {label}{('  ' + str(extra)) if (extra and not ok) else ''}")
    if not ok:
        failures.append(label)


def new_shape(plan):
    """The L2.7.2 recorded plan, its sheets written the NEW way (as the prompt now asks), plus the faults the code must undo."""
    p = copy.deepcopy(plan)
    ws = p["worksheets"]
    ws["beginner"] = {"sheet_kind": "dictation", "instructions_hi": "सुनकर लिखिए।", "example_block": None, "passage_block": None,
                      "dictation_sentences": SENTENCES,
                      # the fault: the model ALSO printed a sentence for the child
                      "problems": [{"number": 1, "problem_hi": "शिक्षक बोलेंगे: 'मोहन ने किताब पढ़ी।' लिखिए।", "answer": "मोहन ने किताब पढ़ी।", "answer_type": "lines"}]}
    for lvl, topic in (("progressor", "मेरा पसंदीदा खेल"), ("proficient", "बारिश का एक दिन")):
        ws[lvl] = {"sheet_kind": "composition", "instructions_hi": "लिखिए।", "required_count": 4,
                   "passage_block": {"title": "पानी बचाओ", "text": "पानी अनमोल है।"},          # the fault: a passage on a writing sheet
                   "writing_task": {"topic_hi": topic, "lines": 8},
                   "checklist": [{"item_hi": "कम से कम 3 वाक्य", "item_en": "3+ sentences"}, {"item_hi": "सभी वाक्य विषय पर", "item_en": "on topic"},
                                 {"item_hi": "हर वाक्य के अंत में ।", "item_en": "each ends with ।"}, {"item_hi": "वाक्य 'और / फिर' से जुड़े", "item_en": "joined"}],
                   "problems": [{"number": 1, "problem_hi": "दो वाक्य 'और' से जोड़िए: राम आया। श्याम आया।", "answer": "राम और श्याम आए।", "answer_type": "lines", "answer_lines": 2},
                                {"number": 2, "problem_hi": f"'{topic}' पर 3-5 जुड़े वाक्य लिखिए।", "answer": "CHECKLIST", "answer_type": "lines"},
                                {"number": 3, "problem_hi": "पूर्ण विराम लगाइए: बारिश हुई बच्चे खेले", "answer": "बारिश हुई। बच्चे खेले।", "answer_type": "box"},
                                {"number": 4, "problem_hi": "बैंक का प्रश्न", "answer": "x", "from_bank": True}]}
    for b in p["rotation_schedule"]["blocks"]:
        if b.get("teach_group") in ("progressor", "proficient"):
            topic = ws[b["teach_group"]]["writing_task"]["topic_hi"]
            b["talking_points"]["you_do_hi"] = f"अब '{topic}' पर वर्कशीट की समस्या 1 में लिखिए।"
    return p


def unit():
    print("which sheet each skill gets")
    check("strand 7 is writing: L2.7.1 dictation; L2.7.2, L3.7.1, L3.7.3 composition; L2.7.3, L3.7.2 usage; L0.7.x, L1.7.x formation; others reading; numeracy none",
          [W.sheet_kind(c) for c in ("L2.7.1", "L2.7.2", "L3.7.1", "L3.7.3", "L0.7.2", "L1.7.3", "L2.7.3", "L3.7.2", "L2.6.1", "L3.6.1")]
          == ["dictation", "composition", "composition", "composition", "formation", "formation", "usage", "usage", "reading", "reading"]
          and W.sheet_kind("N2.3.2", "numeracy") is None)
    sec = W.prompt_section(SKILLS, "r1_literacy")
    check("the prompt names each writing group's sheet and says the passage rules do not apply to them",
          all(f'{lvl} ({c}): sheet_kind "{W.sheet_kind(c)}"' in sec for lvl, c in SKILLS.items()) and "passage_block null" in sec and "CHECKLIST" in sec and "dictation_sentences" in sec)
    check("...the writing topic must be the You Do's and not the teacher's model", "the one the group's You Do names" in sec and "must NOT be the topic" in sec)
    check("no writing group: no section (reading plans are unchanged)", W.prompt_section({"beginner": "L3.6.4", "progressor": "L2.6.1", "proficient": "L3.6.1"}, "r1_literacy") == ""
          and W.prompt_section({"progressor": "N2.3.2"}, "numeracy") == "")

    print("\nthe code makes each writing sheet a writing sheet")
    p = new_shape(SAMPLE)
    log = W.apply_writing_sheets(p, SKILLS, "r1_literacy")
    b = p["worksheets"]["beginner"]
    check("dictation: rebuilt as one numbered blank line per sentence; no sentence is printed for the child", [x["problem_hi"] for x in b["problems"]] == ["वाक्य 1", "वाक्य 2", "वाक्य 3", "वाक्य 4"]
          and [x["answer"] for x in b["problems"]] == SENTENCES and b["required_count"] == 4 and not any("मोहन" in x["problem_hi"] for x in b["problems"]))
    pr = p["worksheets"]["progressor"]
    check("composition: the passage and the bank question are removed", pr["passage_block"] is None and not any(x.get("from_bank") for x in pr["problems"]))
    check("...the writing task is problem 1, marked, with 8 lines and its topic; the part items follow, renumbered", pr["problems"][0].get("writing_task") and pr["problems"][0]["answer"] == "CHECKLIST"
          and pr["problems"][0]["answer_lines"] == 8 and pr["problems"][0]["topic_hi"] == "मेरा पसंदीदा खेल" and [x["number"] for x in pr["problems"]] == [1, 2, 3])
    check("...the checklist is kept (4 items)", len(pr["checklist"]) == 4)
    check("the log says what was changed", any("dictation sheet built from 4" in l for l in log) and any("passage removed" in l for l in log), log)
    check("the new-shape plan passes the writing checks", W.check_writing_sheets(p, SKILLS, "r1_literacy") == [], W.check_writing_sheets(p, SKILLS, "r1_literacy"))

    print("\nthe checks catch what is still wrong")
    q = copy.deepcopy(p)
    q["worksheets"]["progressor"]["checklist"] = q["worksheets"]["progressor"]["checklist"][:2]
    for blk in q["rotation_schedule"]["blocks"]:
        if blk.get("teach_group") == "proficient":
            blk["talking_points"]["i_do_hi"] = "मैं 'बारिश का एक दिन' पर लिखता/लिखती हूँ। हम मेले में गए।"
        if blk.get("teach_group") == "beginner":
            blk["talking_points"]["we_do_hi"] = "बोर्ड पर लिखें: चिड़िया पेड़ पर बैठी है।"
    iss = W.check_writing_sheets(q, SKILLS, "r1_literacy")
    check("a checklist of 2 items", any("checklist has 2" in i for i in iss), iss)
    check("the writing topic is the teacher's own model", any("«बारिश का एक दिन» is the teacher's own model" in i for i in iss), iss)
    check("a dictated sentence is on the board (the lesson)", any("«चिड़िया पेड़ पर बैठी है।» is in the lesson" in i for i in iss), iss)
    q2 = copy.deepcopy(p)
    q2["worksheets"]["beginner"]["problems"][0]["problem_hi"] = "मोहन ने किताब पढ़ी"
    check("a dictated sentence printed on the child's sheet (punctuation ignored)", any("printed on the child's sheet" in i for i in W.check_writing_sheets(q2, SKILLS, "r1_literacy")))
    q3 = copy.deepcopy(p)
    for blk in q3["rotation_schedule"]["blocks"]:
        if blk.get("teach_group") == "progressor":
            blk["talking_points"]["you_do_hi"] = "अब 'हमारा स्कूल' पर लिखिए।"
    check("the You Do names another topic than the sheet's", any("the You Do names the topic «हमारा स्कूल», but the sheet's topic is «मेरा पसंदीदा खेल»" in i for i in W.check_writing_sheets(q3, SKILLS, "r1_literacy")))
    q4 = copy.deepcopy(p)
    for blk in q4["rotation_schedule"]["blocks"]:
        if blk.get("teach_group") == "progressor":
            blk["talking_points"]["you_do_hi"] = "अब आप वर्कशीट पर दिए विषय पर 3-5 जुड़े वाक्य लिखेंगे।"
    check("...but a You Do that points to the sheet's topic ('दिए विषय पर') is fine (the first real run, 13 Nov)", not any("You Do" in i for i in W.check_writing_sheets(q4, SKILLS, "r1_literacy")))
    q5 = copy.deepcopy(p)
    q5["worksheets"]["proficient"]["problems"].append({"number": 9, "problem_hi": "खाली जगह में सही शब्द लिखें (फिर / क्योंकि): 'मैं देर से सोया ___ सुबह देर से उठा।'", "answer": "इसलिए", "answer_type": "box"})
    check("a fill-in answer that is none of the options it offers (the first real run: '(फिर / क्योंकि)' -> 'इसलिए')",
          any("the answer «इसलिए» is not one of the options it offers (फिर / क्योंकि)" in i for i in W.check_writing_sheets(q5, SKILLS, "r1_literacy")))
    q5["worksheets"]["proficient"]["problems"][-1]["answer"] = "फिर"
    check("...and one of them passes", not any("not one of the options" in i for i in W.check_writing_sheets(q5, SKILLS, "r1_literacy")))

    print("\nthe recorded L2.7.2 plan (old shape)")
    old = copy.deepcopy(SAMPLE)
    log = W.apply_writing_sheets(old, SKILLS, "r1_literacy")
    check("its comprehension sheets are left as they are (reshaping would leave questions about a removed passage)",
          old["worksheets"]["progressor"]["problems"] == SAMPLE["worksheets"]["progressor"]["problems"] and old["worksheets"]["progressor"].get("passage_block"))
    check("...its dictation sheet is fixed: the sentences come off the child's sheet", all(x["problem_hi"].startswith("वाक्य ") for x in old["worksheets"]["beginner"]["problems"]))
    iss = W.check_writing_sheets(old, SKILLS, "r1_literacy")
    check("...and the checks report what must be recorded again", any("progressor (composition): has a reading passage" in i for i in iss) and any("problem 1 is not the writing task" in i for i in iss), iss)

    print("\nreading plans are unchanged")
    r = copy.deepcopy(SAMPLE)
    W.apply_writing_sheets(r, {"beginner": "L3.6.4", "progressor": "L2.6.1", "proficient": "L3.6.1"}, "r1_literacy")
    check("nothing changes on a reading plan", r == SAMPLE)

    print("\nthe printed sheet")
    html_c = render_worksheet(p, "progressor", "L2.7.2", "जुड़े वाक्य", "connected sentences", "r1_literacy", str(TODAY))
    check("a composition sheet prints the checklist with tick boxes, and no passage", "जाँच सूची" in html_c and html_c.count('class="tick-box"') == 4 and "अनुच्छेद पढ़" not in html_c)
    check("...the task has lines, not a tracing grid", 'letter-cell' not in html_c.split("जाँच सूची")[0].split("मेरा पसंदीदा खेल")[-1][:2000])
    html_d = render_worksheet(p, "beginner", "L2.7.1", "श्रुतलेख", "dictation", "r1_literacy", str(TODAY))
    check("a dictation sheet says to listen and write on the numbered line, and prints none of the sentences", "सुनकर उसी नंबर की लाइन पर" in html_d and not any(s.rstrip("।") in html_d for s in SENTENCES))

    print("\nthe photo analysis")
    spec_c = W.vision_spec(p["worksheets"]["progressor"])
    vp = build_vision_prompt("progressor", "L2.7.2", "जुड़े वाक्य", p["worksheets"]["progressor"]["problems"], [], [1, 2], domain_id="r1_literacy", writing=spec_c)
    check("a composition is marked against its checklist, item by item (checklist_met)", "THE WRITING TASK" in vp and "checklist_met" in vp and "कम से कम 3 वाक्य" in vp and "Problem(s) 1 ask" in vp)
    vd = build_vision_prompt("beginner", "L2.7.1", "श्रुतलेख", p["worksheets"]["beginner"]["problems"], [], [1, 2], domain_id="r1_literacy", writing=W.vision_spec(p["worksheets"]["beginner"]))
    check("a dictation is marked word by word, matras included, with the wrong words listed", "SPELLING IS THE SKILL" in vd and "wrong_words" in vd)
    check("a reading sheet gets neither", "THE WRITING TASK" not in build_vision_prompt("progressor", "L2.6.1", "x", [{"number": 1, "answer": "a"}], [], [1], domain_id="r1_literacy"))
    child = {"summary": {}, "problems": [{"number": 1, "extracted_answer": "मेरा खेल...", "checklist_met": [True, True, False, True], "is_correct": False},
                                         {"number": 2, "extracted_answer": "राम और श्याम आए।", "is_correct": True},
                                         {"number": 3, "extracted_answer": "बारिश हुई बच्चे खेले", "is_correct": False}]}
    s = rescore(child, 3)
    check("a writing task counts one point per checklist item: 3 of 4 met + 1 of 2 items = 4 of 6", s["correct"] == 4 and s["total_problems"] == 6, s)
    child["problems"][0]["extracted_answer"] = ""
    check("...a blank task earns nothing, and still counts its 4 points", rescore(child, 3)["correct"] == 1 and rescore(child, 3)["total_problems"] == 6)

    print("\nthe teacher's lines as instructions (15 Nov: the paired 'लिखता/लिखती हूँ' was slow to read in class)")
    ti = lambda s: hindi_style.teacher_instructions(s)[0]
    live = "मैं बोर्ड पर 'दीदी खेलती है।' सुनकर लिखती/लिखता हूँ और ज़ोर से बोलता/बोलती हूँ: 'दी' में बड़ी ई की मात्रा है। फिर खाली जगह छोड़ता/छोड़ती हूँ और अंत में । लगाता/लगाती हूँ।"
    check("the live I Do of 15 Nov: every pair, either order, becomes an instruction and 'मैं' goes; the quoted sentence is kept",
          ti(live) == "बोर्ड पर 'दीदी खेलती है।' सुनकर लिखें और ज़ोर से बोलें: 'दी' में बड़ी ई की मात्रा है। फिर खाली जगह छोड़ें और अंत में । लगाएँ।", ti(live))
    check("future pairs ('बोलूँगा/बोलूँगी', 'उठाऊँगा/उठाऊँगी'), 'दे' and 'कर', and 'पढ़ा रहा/रही हूँ'",
          ti("मैं हर वाक्य दो बार बोलूँगा/बोलूँगी। मैं कुछ चीज़ें उठाऊँगा/उठाऊँगी। मैं चीज़ें देती/देता हूँ: कंकड़। गोला करता/करती हूँ। मैं पढ़ा रहा/रही हूँ।")
          == "हर वाक्य दो बार बोलें। कुछ चीज़ें उठाएँ। चीज़ें दें: कंकड़। गोला करें। पढ़ाएँ।")
    check("one gender only, with 'मैं' in the clause: 'अब मैं ... छाँटती हूँ' -> 'अब ... छाँटें'; 'सकता/सकती हूँ' -> 'सकते हैं'",
          ti("अब मैं 'बड़े' और 'छोटे' में छाँटती हूँ।") == "अब 'बड़े' और 'छोटे' में छाँटें।" and ti("अगर मैं जूते छाँटूँ, तो किस नियम से छाँट सकती/सकता हूँ?") == "अगर मैं जूते छाँटूँ, तो किस नियम से छाँट सकते हैं?")
    check("never inside quotes (a dictation sentence, a girl's letter), never a story line without 'मैं', never a clause spoken to the children; and idempotent",
          ti("बोलें 'मैं स्कूल जाती हूँ।' और पत्र पढ़ें: 'मैं गाँव में रहती हूँ।'") == "बोलें 'मैं स्कूल जाती हूँ।' और पत्र पढ़ें: 'मैं गाँव में रहती हूँ।'"
          and ti("रानी गाती हूँ कहती है।") == "रानी गाती हूँ कहती है।" and ti("बच्चो, मैं आपको तीन सुराग दूँगी।") == "बच्चो, मैं आपको तीन सुराग दूँगी।" and ti(ti(live)) == ti(live))
    pl = {"rotation_schedule": {"blocks": [{"teach_group": "beginner", "talking_points": {"i_do_hi": "मैं बोलती हूँ।"}, "cfu": [{"question_hi": "मैं बोर्ड पर 'पुल' लिखता/लिखती हूँ। यह 1) पुल है या 2) पूल?"}]}]},
          "worksheets": {"beginner": {"problems": [{"problem_hi": "'मैं गाती हूँ', रानी ने कहा।"}]}}}
    hindi_style.soften_plan(pl)
    blk = pl["rotation_schedule"]["blocks"][0]
    check("in a plan: the teacher's lines and the CFU question become instructions; a girl in a worksheet story keeps her words",
          blk["talking_points"]["i_do_hi"] == "बोलें।" and blk["cfu"][0]["question_hi"] == "बोर्ड पर 'पुल' लिखें। यह 1) पुल है या 2) पूल?"
          and "मैं गाती हूँ" in pl["worksheets"]["beginner"]["problems"][0]["problem_hi"], blk)
    src = open(os.path.join(HERE, "..", "app", "services", "plan_service.py"), encoding="utf-8").read()
    check("the style runs again AFTER the CFU step (the first real run's top-up question said 'मैं बोलती/बोलता हूँ'), before the plan check",
          src.index("CFU check skipped") < src.index("Hindi style after the CFU step") < src.index("hindi_style.check_teacher_text(plan_json)"))
    warn = hindi_style.check_teacher_text({"anchor": {"narration_hi": "बच्चो, मैं आपको तीन सुराग दूँगी।"},
                                           "rotation_schedule": {"blocks": [{"talking_points": {"i_do_hi": "'है' पर ऊपर दो बिंदी वाला ै है। 'दुःख' में दो बिंदु वाला विसर्ग ः है।"}}]}})
    check("the plan check: a gendered 'मैं' left in the teacher's lines, and ै called a बिंदी (the live I Do); the विसर्ग's two dots are right",
          len(warn) == 2 and "first person" in warn[0] and "named wrongly" in warn[1] and "विसर्ग" not in warn[1].split("«")[1].split("»")[0], warn)


async def flow():
    print("\nthrough plan generation (the AI is a fake)")
    db = await _scratch.connect()
    levels = {1: "beginner", 2: "beginner", 3: "progressor", 4: "progressor", 5: "progressor", 6: "proficient", 7: "proficient"}
    teacher_id, school = await _scratch.make_class(db, {r: (lv, lv) for r, lv in levels.items()}, grade="grade_2", domain="r1_literacy") \
        if "domain" in _scratch.make_class.__code__.co_varnames else await _scratch.make_class(db, {r: (lv, lv) for r, lv in levels.items()}, grade="grade_2")
    reply = new_shape(SAMPLE)
    seen = {}

    class Fake:
        async def create(self, **kw):
            seen["prompt"] = kw["messages"][0]["content"]
            return NS(content=[NS(type="text", text=json.dumps(reply, ensure_ascii=False))], stop_reason="end_turn", usage=NS(input_tokens=6000, output_tokens=9000))
    real_client = anthropic.AsyncAnthropic
    anthropic.AsyncAnthropic = lambda **kw: NS(messages=Fake())
    try:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            res = await plan_service.generate_dainik_yojana(db, teacher_id, "L2.7.2", "r1_literacy", TODAY)
        row = await db.fetchrow("SELECT plan_content, groups_snapshot FROM daily_plans WHERE teacher_id = $1 AND plan_date = $2 AND domain_id = 'r1_literacy'", teacher_id, TODAY)
        pc = json.loads(row["plan_content"]) if isinstance(row["plan_content"], str) else row["plan_content"]
        snap = json.loads(row["groups_snapshot"]) if isinstance(row["groups_snapshot"], str) else row["groups_snapshot"]
        skills = {lvl: (snap.get(lvl) or {}).get("target") for lvl in ("beginner", "progressor", "proficient")}
        check("(the fixture: the class's groups are on writing skills)", all(W.sheet_kind(c) in ("dictation", "composition", "formation") for c in skills.values() if c), skills)
        prompt = seen.get("prompt", "")
        check("the prompt carries the WRITING WORKSHEETS rules, and no bank passage for a writing group", "### WRITING WORKSHEETS" in prompt
              and not any(f"- {lvl} worksheet: passage_id" in prompt for lvl in ("progressor", "proficient") if W.sheet_kind(skills.get(lvl)) != "reading"))
        wb = pc["worksheets"]["beginner"]
        if W.sheet_kind(skills.get("beginner")) == "dictation":
            check("the stored beginner sheet is a dictation sheet with blank numbered lines", wb.get("sheet_kind") == "dictation" and all(x["problem_hi"].startswith("वाक्य ") for x in wb["problems"]))
        wp = pc["worksheets"]["progressor"]
        check("the stored progressor sheet is a composition: task first, checklist, no passage", wp.get("sheet_kind") == "composition" and wp["problems"][0].get("writing_task") and wp.get("passage_block") is None)
        check("the generation log names the writing sheets", "Writing sheet:" in out.getvalue())
    finally:
        anthropic.AsyncAnthropic = real_client
        await _scratch.remove_class(db, teacher_id, school)
        await db.close()


FLUENCY_SAMPLE = json.load(open(os.path.join(HERE, "fixtures", "L2.5.1_recorded_before_141126.json"), encoding="utf-8"))
FL_SKILLS = {"beginner": "L3.6.2", "progressor": "L2.5.1", "proficient": "L2.6.1"}
WORDS = ["बरसात", "इकट्ठा", "ज़रूरी", "सीमित", "किसान", "उपयोग"]


def fluency_shape(plan, skills=FL_SKILLS):
    """The L2.5.1 recorded plan with the Progressors' sheet written the NEW (reading-aloud) way, plus faults for the code to undo."""
    p = copy.deepcopy(plan)
    ws = p["worksheets"]["progressor"]
    ws["warmup_words"] = WORDS
    ws["problems"] = [{"number": n, "problem_hi": f"सवाल {n}", "answer": "x"} for n in range(1, 6)]           # 5 questions: too many for a practice sheet
    ws["problems"][3]["from_bank"] = True
    for b in p["rotation_schedule"]["blocks"]:
        if b.get("teach_group") == "progressor":
            b["talking_points"]["you_do_hi"] = "वर्कशीट का अभ्यास करें। मैं ऐप में दिखाए गए बच्चों को एक-एक मिनट सुनूँगा/सुनूँगी।"
    return p


def unit_fluency():
    print("\nreading aloud: a practice sheet (14 Nov)")
    check("the five reading-aloud skills are 'fluency'; they KEEP their passage (not in writing_levels)",
          [W.sheet_kind(c) for c in ("L1.5.1", "L2.5.1", "L2.5.2", "L3.5.1", "L3.5.2")] == ["fluency"] * 5 and W.writing_levels(FL_SKILLS, "r1_literacy") == set())
    sec = W.prompt_section(FL_SKILLS, "r1_literacy")
    check("the prompt: a READING-ALOUD section with warm-up words, three readings, pair reading, at most 3 questions, and no 'every child'",
          "### READING-ALOUD WORKSHEETS" in sec and 'progressor (L2.5.1): sheet_kind "fluency"' in sec and "warmup_words" in sec and "THREE times" in sec
          and "partner follows with a finger" in sec and "at most 3" in sec and "ऐप में दिखाए गए बच्चों को एक-एक मिनट" in sec and "Never 'हर बच्चे से'" in sec and "### WRITING WORKSHEETS" not in sec)
    check("...the expression sentences only for L2.5.2 / L3.5.2", "expression_sentences" not in sec and "expression_sentences" in W.prompt_section({"progressor": "L2.5.2"}, "r1_literacy"))
    check("...and a plan with writing AND reading-aloud groups gets both sections", all(h in W.prompt_section({"beginner": "L2.7.1", "progressor": "L2.5.1"}, "r1_literacy")
                                                                                     for h in ("### WRITING WORKSHEETS", "### READING-ALOUD WORKSHEETS")))
    p = fluency_shape(FLUENCY_SAMPLE)
    log = W.apply_writing_sheets(p, FL_SKILLS, "r1_literacy")
    ws = p["worksheets"]["progressor"]
    check("the code: practice, the passage kept, 3 questions with the bank's first, renumbered", ws["sheet_kind"] == "fluency" and ws["practice"] is True and ws.get("passage_block")
          and [x["problem_hi"] for x in ws["problems"]] == ["सवाल 4", "सवाल 1", "सवाल 2"] and [x["number"] for x in ws["problems"]] == [1, 2, 3] and ws["required_count"] == 3, (ws["problems"], log))
    check("...and the new-shape sheet passes the checks", W.check_writing_sheets(p, FL_SKILLS, "r1_literacy") == [], W.check_writing_sheets(p, FL_SKILLS, "r1_literacy"))
    q = copy.deepcopy(p)
    for b in q["rotation_schedule"]["blocks"]:
        if b.get("teach_group") == "progressor":
            b["talking_points"]["you_do_hi"] = "मैं हर बच्चे से अनुच्छेद पढ़वाकर गति जाँचूँगा/जाँचूँगी।"
    q["worksheets"]["progressor"]["warmup_words"] = WORDS[:2]
    iss = W.check_writing_sheets(q, FL_SKILLS, "r1_literacy")
    check("checks: a You Do that says 'हर बच्चे' (every child), and too few warm-up words", any("«हर बच्चे»" in i for i in iss) and any("2 warm-up word(s), not 6-8" in i for i in iss), iss)
    q2 = copy.deepcopy(p)
    q2["worksheets"]["progressor"]["passage_block"] = None
    check("...no passage to read three times", any("no passage to read aloud three times" in i for i in W.check_writing_sheets(q2, FL_SKILLS, "r1_literacy")))
    check("...an expression skill with no sentences to read with the marks", any("no 3-4 sentences" in i for i in W.check_writing_sheets(p, {**FL_SKILLS, "progressor": "L2.5.2"}, "r1_literacy")))
    old = copy.deepcopy(FLUENCY_SAMPLE)
    W.apply_writing_sheets(old, FL_SKILLS, "r1_literacy")
    check("the recorded L2.5.1 plan (old shape): marked as practice, its questions left as they are, and reported", old["worksheets"]["progressor"]["practice"] is True
          and old["worksheets"]["progressor"]["problems"] == FLUENCY_SAMPLE["worksheets"]["progressor"]["problems"]
          and any("no warm-up words" in i for i in W.check_writing_sheets(old, FL_SKILLS, "r1_literacy")))
    check("the photo analysis: a practice sheet, never marked", W.vision_spec(ws) == {"kind": "fluency", "practice": True})
    pe = copy.deepcopy(p)
    pe["worksheets"]["progressor"]["expression_sentences"] = ["क्या तुम आओगे?", "वाह, कितना सुंदर!", "हम घर गए।"]
    html = render_worksheet(pe, "progressor", "L2.5.2", "विराम पर रुककर पढ़ता है", "pauses", "r1_literacy", str(TODAY))
    check("the printed sheet: the practice note, the warm-up words with tick boxes, three reading ticks, pair reading, the expression sentences",
          "यह अभ्यास है; जाँच शिक्षक के साथ एक मिनट पढ़कर होगी" in html and all(w in html for w in WORDS) and html.count('class="reread-tick"') == 3
          and 'data-kind="pair-reading"' in html and "वाह, कितना सुंदर!" in html and html.count('class="tick-box"') == len(WORDS) + 3 + 3)
    html_r = render_worksheet(SAMPLE, "progressor", "L2.7.2", "x", "x", "r1_literacy", str(TODAY))
    check("...and none of it on any other sheet", 'data-kind="fluency-practice"' not in html_r and 'class="reread-tick"' not in html_r)
    check("the plan prompt: a pace for EVERY teach block, not only a re-teach", "Pace of EVERY teach block" in open(os.path.join(HERE, "..", "..", "prompts", "orchestrate.py"), encoding="utf-8").read())


async def flow_orf_sample():
    print("\nreading aloud: 4 children a day, those heard least recently first (14 Nov)")
    from app.services import review_service
    db = await _scratch.connect()
    rolls = list(range(1, 13))
    levels = {r: ("progressor", "progressor") for r in rolls}
    teacher_id, school = await _scratch.make_class(db, levels, grade="grade_2")
    try:
        class Fake:
            async def create(self, **kw):
                return NS(content=[NS(type="text", text=json.dumps(FLUENCY_SAMPLE, ensure_ascii=False))], stop_reason="end_turn", usage=NS(input_tokens=1, output_tokens=1))
        real_client = anthropic.AsyncAnthropic
        anthropic.AsyncAnthropic = lambda **kw: NS(messages=Fake())
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                await plan_service.generate_dainik_yojana(db, teacher_id, "L2.5.1", "r1_literacy", TODAY)
        finally:
            anthropic.AsyncAnthropic = real_client
        cov = lambda **k: review_service.get_review_coverage(db, teacher_id, TODAY, "r1_literacy", "progressor", channel="orf", **k)
        c0 = await cov()
        skill = c0["competency_id"]
        check("(the fixture: 12 Progressors on a reading-aloud skill)", len(c0["group_rolls"]) == 12 and W.sheet_kind(skill) == "fluency", (c0["group_rolls"], skill))
        s0 = c0["sample"]
        check("nobody heard yet: 4 children, the first by roll number, rotation on, 8 later", s0["size"] == 4 and s0["group_size"] == 12 and s0["rolls"] == [1, 2, 3, 4]
              and s0.get("rotation") is True and s0.get("later") == 8 and s0["mode"] == "sample", s0)
        from datetime import timedelta
        for r in (1, 2, 3, 4):           # heard two days ago
            await review_service.record_orf_assessment(db, teacher_id, TODAY - timedelta(days=2), {"roll_number": r, "cwpm": 40, "error_count": 2, "passage_id": None, "competency_id": skill})
        for r in (5, 6):                 # heard yesterday
            await review_service.record_orf_assessment(db, teacher_id, TODAY - timedelta(days=1), {"roll_number": r, "cwpm": 40, "error_count": 2, "passage_id": None, "competency_id": skill})
        s1 = (await cov())["sample"]
        check("then the never-heard come first (7-10), not those heard yesterday or before", s1["rolls"] == [7, 8, 9, 10], s1)
        s2 = (await cov(absent=[8]))["sample"]
        check("an absent child is skipped and the next in turn is taken", s2["rolls"] == [7, 9, 10, 11], s2)
        await review_service.record_orf_assessment(db, teacher_id, TODAY, {"roll_number": 7, "cwpm": 40, "error_count": 1, "passage_id": None, "competency_id": skill})
        s3 = (await cov())["sample"]
        check("a reading recorded TODAY does not reshuffle today's children (stable all day), and shows as done", s3["rolls"] == [7, 8, 9, 10] and s3["done"] == [7], s3)
        obs = (await review_service.get_review_coverage(db, teacher_id, TODAY, "r1_literacy", "progressor", channel="observed"))["sample"]
        check("observation sampling is unchanged (40%, at least 6, no rotation flag)", obs["size"] == 6 and "rotation" not in obs, obs)
    finally:
        await _scratch.remove_class(db, teacher_id, school)
        await db.close()


def unit_fluency_you_do():
    print("\nthe first real fluency run (14 Nov): the You Do pointed at questions the code had removed")
    yd = "प्रगतिशील समूह वर्कशीट पर अनुच्छेद तीन बार पढ़ें और 1 से 6 तक के प्रश्न पहले करें; बाकी अतिरिक्त हैं। " + W.LISTEN_SENTENCE
    plan ={"rotation_schedule": {"blocks": [{"type": "teach", "teach_group": "progressor", "talking_points": {"you_do_hi": yd}}]},
            "worksheets": {"progressor": {"passage_block": {"title": "किसान और बारिश", "text": "रामू किसान है।"}, "warmup_words": ["किसान", "फ़सल", "चिंतित", "आसमान", "सूखने", "ख़ुशी"],
                                          "problems": [{"number": i, "problem_hi": f"प्रश्न {i}?", "answer": "x"} for i in range(1, 7)]}}}
    sk = {"progressor": "L2.5.1"}
    before = copy.deepcopy(plan)
    W._apply_fluency("progressor", before["worksheets"]["progressor"])           # trimmed, but the You Do not fitted: what the run produced
    check("the check flags a You Do that sends the group to questions beyond the sheet", any("questions beyond the sheet's 3" in i for i in W.check_writing_sheets(before, sk, "r1_literacy")))
    log = W.apply_writing_sheets(plan, sk, "r1_literacy")
    new = plan["rotation_schedule"]["blocks"][0]["talking_points"]["you_do_hi"]
    check("the code fits it: '1 से 3 तक के प्रश्न पहले करें।', and the extras (there are none) are dropped", "1 से 3 तक के प्रश्न पहले करें।" in new and "अतिरिक्त" not in new and any("You Do fitted" in l for l in log), new)
    check("...the rest of the You Do is untouched, and the checks then pass", W.LISTEN_SENTENCE in new and W.check_writing_sheets(plan, sk, "r1_literacy") == [],
          W.check_writing_sheets(plan, sk, "r1_literacy"))
    other = {"rotation_schedule": {"blocks": [{"teach_group": "progressor", "talking_points": {"you_do_hi": "प्रश्न 1-6 करें, बाकी प्रश्न अतिरिक्त हैं। सवाल 1 से 2 पढ़ें।"}}]}}
    W._fit_you_do(other, "progressor", 3)
    check("'प्रश्न 1-6' becomes 'प्रश्न 1-3'; a range within the sheet ('सवाल 1 से 2') stays", other["rotation_schedule"]["blocks"][0]["talking_points"]["you_do_hi"] == "प्रश्न 1-3 करें। सवाल 1 से 2 पढ़ें।",
          other["rotation_schedule"]["blocks"][0]["talking_points"]["you_do_hi"])
    check("the prompt gives the exact sentence to end the You Do with (the model had copied the quoted phrase into its text)",
          "'ऐप में दिखाए गए बच्चों को एक-एक मिनट पढ़ते हुए सुनें।'" in W.prompt_section({"progressor": "L2.5.1"}, "r1_literacy") and "'प्रश्न 1 से 3'" in W.prompt_section({"progressor": "L2.5.1"}, "r1_literacy"))


# the N0.1.1 plan as it was recorded before 14 Nov (old shape: "4 लाल गेंद… लाल कितनी?"): a fixture, since the recorded plan is now the new one
N0 = json.load(open(os.path.join(HERE, "fixtures", "N0.1.1_recorded_before_141126.json"), encoding="utf-8"))
OBS = {"beginner": "N0.1.1", "progressor": "N1.4.1", "proficient": "N1.4.2"}
LOOK = {"achieved_hi": "एक ही नियम से सारी चीज़ें छाँटता है और नियम बताता है", "partial_hi": "मदद से छाँटता है या बीच में नियम बदलता है",
        "not_yet_hi": "नियम से नहीं छाँट पाता", "achieved_en": "sorts all by one rule and says it", "partial_en": "with help, or changes the rule", "not_yet_en": "cannot sort by a rule"}
GRID = [{"s": "△", "size": "big", "colour": None}, {"s": "○", "size": "big", "colour": None}, {"s": "△", "size": "small", "colour": None},
        {"s": "□", "size": "big", "colour": None}, {"s": "△", "size": "big", "colour": None}, {"s": "○", "size": "small", "colour": None},
        {"s": "□", "size": "small", "colour": None}, {"s": "△", "size": "small", "colour": None}]


def observed_shape(plan):
    """The N0.1.1 recorded plan, its Beginner sheet written the NEW way: a task to watch, materials, what to look for, structured back-up items."""
    p = copy.deepcopy(plan)
    p["worksheets"]["beginner"] = {
        "sheet_kind": "observed", "instructions_hi": "बोर्ड से बनाएँ और करें।",
        "observe": {"task_hi": "पत्तियों और कंकड़ों को एक नियम से दो ढेरों में छाँटें और नियम बताएँ।", "task_en": "Sort leaves and pebbles by one rule and say the rule.",
                    "kit_materials_hi": [], "local_materials_hi": ["पत्तियाँ", "कंकड़", "बटन"], "look_for": LOOK},
        "problems": [{"item_type": "symbol_grid", "grid": GRID, "target": {"s": "△"}, "problem_hi": "सभी △ पर गोला लगाएँ।", "answer": "model's own, ignored"},
                     {"item_type": "symbol_grid", "grid": GRID[:5] + [{"s": "○", "size": "big", "colour": None}], "target": {"size": "small"}, "problem_hi": "सभी छोटे पर गोला लगाएँ।"},
                     {"item_type": "compare_boxes", "a": {"s": "★", "count": 6}, "b": {"s": "★", "count": 4}, "ask": "more", "problem_hi": "जिस डिब्बे में ज़्यादा हैं, उस पर ✓ लगाएँ।"},
                     {"item_type": "compare_bars", "a": 4, "b": 7, "ask": "longer", "problem_hi": "जो पट्टी लंबी है, उस पर ✓ लगाएँ।"},
                     {"item_type": "symbol_grid", "grid": [{"s": "X"}], "target": {"s": "X"}, "problem_hi": "broken"}]}
    for b in p["rotation_schedule"]["blocks"]:
        if b.get("teach_group") == "beginner":
            b["talking_points"]["you_do_hi"] = "अब आप पत्तियाँ और कंकड़ लेकर एक नियम से दो ढेर बनाएँ और नियम बताएँ। चीज़ें न हों तो बोर्ड से सवाल 1-4 कॉपी में बनाएँ। " + W.WATCH_SENTENCE
    return p


def unit_observed():
    print("\nobserved skills (14 Nov): a task the teacher watches, its materials, what to look for, a back-up sheet the board can show")
    check("observed skills, both subjects: N0.1.1 and N1.4.1 'observed' (numeracy), L2.3.1 and L2.6.2 'observed' (Hindi); written maths stays None, writing kinds stay theirs",
          [W.sheet_kind("N0.1.1", "numeracy"), W.sheet_kind("N1.4.1", "numeracy"), W.sheet_kind("L2.3.1"), W.sheet_kind("L2.6.2"), W.sheet_kind("N2.3.2", "numeracy"), W.sheet_kind("L2.7.1"), W.sheet_kind("L2.5.1")]
          == ["observed", "observed", "observed", "observed", None, "dictation", "fluency"])
    check("an observed word-reading skill gets no passage (L2.3.1), an observed comprehension skill keeps its passage (L2.6.2)",
          W.writing_levels({"progressor": "L2.3.1", "proficient": "L2.6.2"}, "r1_literacy") == {"progressor"})
    W.register_observed(["N0.1.1"])
    check("the database's list replaces the known one (and an empty answer keeps it)", W.sheet_kind("N1.4.1", "numeracy") is None and (W.register_observed([]) or W.sheet_kind("N0.1.1", "numeracy") == "observed"))
    W.register_observed(sorted({"N0.1.1", "N1.4.1", "N1.4.2", "L2.3.1", "L2.6.2", "L1.4.2", "N0.1.2"} | set(W.OBSERVED)))
    sec = W.prompt_section(OBS, "numeracy")
    check("the prompt: OBSERVED-SKILL TASKS with the task, kit TLM or everyday objects, A / PA / NA for the task, the exact watching sentence, no 'every child'",
          "### OBSERVED-SKILL TASKS" in sec and 'beginner (N0.1.1): sheet_kind "observed"' in sec and "kit_materials_hi" in sec and "local_materials_hi" in sec
          and "look_for" in sec and W.WATCH_SENTENCE in sec and "'हर बच्चे'" in sec and "No item may state its own answer" in sec)
    check("...maths groups get the structured items (symbol_grid, compare_boxes, compare_bars) with drawable symbols; Hindi groups get reading and spoken tasks",
          all(t in sec for t in ("symbol_grid", "compare_boxes", "compare_bars", "○ △ □")) and "symbol_grid" not in W.prompt_section({"progressor": "L2.3.1"}, "r1_literacy")
          and "read to a partner" in W.prompt_section({"progressor": "L2.3.1"}, "r1_literacy"))

    p = observed_shape(N0)
    log = W.apply_writing_sheets(p, {"beginner": "N0.1.1"}, "numeracy")
    b = p["worksheets"]["beginner"]
    g1, g2, cb, bars = b["problems"]
    check("practice, the task kept and cleaned, and the malformed grid dropped with a log line", b["sheet_kind"] == "observed" and b["practice"] is True and b["observe"]["local_materials_hi"] == ["पत्तियाँ", "कंकड़", "बटन"]
          and len(b["problems"]) == 4 and any("1 malformed structured item(s) dropped" in l for l in log), log)
    check("symbol_grid by shape: the answer is COMPUTED (4 triangles, cells 1, 3, 5, 8), never the model's", g1["answer"] == "4 (खाने 1, 3, 5, 8)" and g1["matches"] == [1, 3, 5, 8], g1["answer"])
    check("...the board text names sizes (they differ) and draws each cell", g1["board_hi"].split("  ")[:3] == ["बड़ा △", "बड़ा ○", "छोटा △"], g1["board_hi"])
    check("symbol_grid by size: the small ones (cell 3)", g2["answer"] == "1 (खाने 3)", g2["answer"])
    odd = W.structure_item({"item_type": "symbol_grid", "grid": [{"s": "○"}, {"s": "○"}, {"s": "△"}, {"s": "○"}], "target": {"odd_one_out": True}, "problem_hi": "जो अलग है उसे काटें।"})
    col = W.structure_item({"item_type": "symbol_grid", "grid": [{"s": "○", "colour": "red"}, {"s": "○", "colour": "blue"}, {"s": "△", "colour": "red"}, {"s": "□"}], "target": {"colour": "red"}, "problem_hi": "x"})
    check("odd one out: the one cell that differs (cell 3); a colour rule is dropped (27 Nov: no colour on paper or on the board)", odd["answer"] == "खाना 3" and col is None, (odd["answer"], col))
    check("compare_boxes: 'more' with 6 and 4 is क, drawn in fives as 'क: ★★★★★  ★ | ख: ★★★★' (1 Dec)", cb["answer"] == "क" and cb["board_hi"] == "क: ★★★★★  ★   |   ख: ★★★★", cb["board_hi"])
    check("...'more' with 3 and 7 is ख, and 'less' with 3 and 7 is क", W.structure_item({"item_type": "compare_boxes", "a": {"s": "●", "count": 3}, "b": {"s": "●", "count": 7}, "ask": "more"})["answer"] == "ख"
          and W.structure_item({"item_type": "compare_boxes", "a": {"s": "●", "count": 3}, "b": {"s": "●", "count": 7}, "ask": "less"})["answer"] == "क")
    odd2 = W.structure_item({"item_type": "symbol_grid", "grid": [{"s": "○", "size": "big"}, {"s": "△", "size": "big"}, {"s": "□", "size": "big"}, {"s": "○", "size": "small"}], "target": {"odd_one_out": True}, "problem_hi": "x"})
    check("odd one out by size among three shapes: cell 4 (the shapes differ in three ways, so shape is not the odd one)", odd2["answer"] == "खाना 4", odd2["answer"])
    two_big = [{"s": "★", "size": "small", "colour": "green"}] * 6 + [{"s": "★", "size": "big", "colour": "green"}] * 2
    check("an 'odd one out' with NO single different cell (two big stars among six small: a real plan, 20 Nov) is dropped, not kept with a blank answer",
          W.structure_item({"item_type": "symbol_grid", "grid": two_big, "target": {"odd_one_out": True}, "problem_hi": "जो अलग है उसे काटें।"}) is None)
    # 27 Nov (Balvatika): shape, size and FILL on paper; never colour
    def cell(sh, size="big", fill=None, colour=None):
        return {"s": sh, "size": size, **({"fill": fill} if fill else {}), **({"colour": colour} if colour else {})}
    fill_grid = [cell("○", fill="solid"), cell("○", fill="hollow"), cell("△", fill="solid"), cell("□", fill="hollow"), cell("○", fill="solid"), cell("△", fill="hollow")]
    f1 = W.structure_item({"item_type": "symbol_grid", "grid": fill_grid, "target": {"fill": "solid"}, "problem_hi": "सभी भरी आकृतियों पर गोला लगाएँ।"})
    check("a FILL rule: the filled shapes (cells 1, 3, 5), the board line says भरा / खाली, drawn with ● ▲ ■ and ○ △ □", f1["answer"] == "3 (खाने 1, 3, 5)" and f1["matches"] == [1, 3, 5]
          and f1["board_hi"].split("  ")[:2] == ["भरा ●", "खाली ○"] and [c["s"] for c in f1["grid"]] == ["●", "○", "▲", "□", "●", "△"], (f1["answer"], f1["board_hi"]))
    sh = W.structure_item({"item_type": "symbol_grid", "grid": fill_grid, "target": {"s": "△"}, "problem_hi": "सभी तिकोन आकृतियों पर गोला लगाएँ।"})
    check("a SHAPE rule counts a filled and a hollow triangle alike (cells 3 and 6)", sh["matches"] == [3, 6], sh["matches"])
    check("a fill rule on a grid with a ◇ or ★ (which have only one form) is dropped", W.structure_item({"item_type": "symbol_grid", "grid": fill_grid[:5] + [cell("★")], "target": {"fill": "solid"}, "problem_hi": "x"}) is None)
    check("a colour the model still sends is ignored: the cells hold no colour, the board line has no colour word",
          all("colour" not in c for c in W.structure_item({"item_type": "symbol_grid", "grid": [cell("△", "big", colour="red"), cell("△", "small", colour="blue"), cell("○", "big", colour="red"), cell("△", "big", colour="blue")],
                                                           "target": {"s": "△"}, "problem_hi": "x"})["grid"]))
    plain = W.structure_item({"item_type": "symbol_grid", "grid": [cell("○", colour="red"), cell("△", colour="red"), cell("○", colour="red"), cell("□", colour="red")], "target": {"s": "○"}, "problem_hi": "x"})
    check("...board line: no colour word even when every cell was given a colour", not any(w in plain["board_hi"] for w in ("लाल", "नीला", "हरा", "पीला", "काला")), plain["board_hi"])
    only_colour = W.structure_item({"item_type": "symbol_grid", "grid": [cell("□", colour="green"), cell("□", colour="green"), cell("□", colour="red"), cell("□", colour="green")], "target": {"odd_one_out": True}, "problem_hi": "x"})
    check("an odd one out that differs ONLY in colour has no answer without colour: dropped", only_colour is None)
    # a plan stored before 27 Nov (the recorded N0.1.1 sample): the colour questions go, the numbers and the core count follow, the board lines lose their colour words
    old = {"worksheets": {"proficient": {"sheet_kind": "observed", "required_count": 4, "problems": [
        {"item_type": "symbol_grid", "number": 1, "grid": [{"s": "△", "size": "big", "colour": "red"}, {"s": "○", "size": "big", "colour": "blue"}, {"s": "△", "size": "small", "colour": "red"}, {"s": "□", "size": "big", "colour": "blue"}],
         "target": {"colour": "red"}, "matches": [1, 3], "answer": "2 (खाने 1, 3)", "board_hi": "लाल बड़ा △  नीला बड़ा ○ ..."},
        {"item_type": "symbol_grid", "number": 2, "grid": [{"s": "△", "size": "big", "colour": "red"}, {"s": "○", "size": "big", "colour": "blue"}, {"s": "△", "size": "small", "colour": "red"}, {"s": "□", "size": "big", "colour": "blue"}],
         "target": {"s": "△"}, "matches": [1, 3], "answer": "2 (खाने 1, 3)", "board_hi": "लाल बड़ा △  नीला बड़ा ○ ..."},
        {"item_type": "symbol_grid", "number": 3, "grid": [{"s": "△", "size": "big", "colour": "red"}, {"s": "△", "size": "big", "colour": "red"}, {"s": "△", "size": "small", "colour": "red"}, {"s": "△", "size": "big", "colour": "red"}],
         "target": {"size": "small"}, "matches": [3], "answer": "1 (खाने 3)", "board_hi": "लाल बड़ा △ ..."},
        {"item_type": "symbol_grid", "number": 4, "grid": [{"s": "□", "size": "big", "colour": "green"}, {"s": "□", "size": "big", "colour": "red"}, {"s": "□", "size": "big", "colour": "green"}],
         "target": {"odd_one_out": True}, "matches": [2], "answer": "खाना 2", "board_hi": "हरा □ ..."}]}}}
    W.paper_safe(old)
    pr = old["worksheets"]["proficient"]["problems"]
    check("a stored plan: the colour rule and the odd-one-out-by-colour are dropped; the other two stay, renumbered 1 and 2, and the core count follows (4 -> 2)",
          [x["number"] for x in pr] == [1, 2] and [x["target"] for x in pr] == [{"s": "△"}, {"size": "small"}] and old["worksheets"]["proficient"]["required_count"] == 2, (pr, old["worksheets"]["proficient"]["required_count"]))
    check("...and no colour is left in the cells or the board lines", all("colour" not in c for x in pr for c in x["grid"]) and not any(w in x["board_hi"] for x in pr for w in ("लाल", "नीला", "हरा")), [x["board_hi"] for x in pr])
    check("the colour is checked with real objects: N0.1.1's observed task carries the teacher's line (ढक्कन, क्रेयॉन, पत्तियाँ); another skill does not",
          "ढक्कन" in W.COLOUR_TASK["hi"] and "N0.1.1" in W.COLOUR_TASK_SKILLS and "N0.1.2" not in W.COLOUR_TASK_SKILLS)
    check("compare_bars: 'longer' with 4 and 7 is ख; 'shorter' flips it; equal lengths or counts are dropped", bars["answer"] == "ख"
          and W.structure_item({"item_type": "compare_bars", "a": 4, "b": 7, "ask": "shorter"})["answer"] == "क"
          and W.structure_item({"item_type": "compare_bars", "a": 5, "b": 5, "ask": "longer"}) is None
          and W.structure_item({"item_type": "compare_boxes", "a": {"s": "★", "count": 3}, "b": {"s": "★", "count": 3}, "ask": "more"}) is None)
    check("the new-shape sheet passes the checks", W.check_writing_sheets(p, {"beginner": "N0.1.1"}, "numeracy") == [], W.check_writing_sheets(p, {"beginner": "N0.1.1"}, "numeracy"))
    lit = {"worksheets": {lvl: {"passage_block": {"title": "पानी बचाओ", "text": "पानी अनमोल है।"},
                                "observe": {"task_hi": "बोर्ड के शब्द साथी को पढ़कर सुनाएँ।", "local_materials_hi": ["शब्द-पर्चियाँ"], "look_for": LOOK},
                                "problems": [{"number": 1, "problem_hi": "बैंक का प्रश्न", "answer": "x", "from_bank": True}, {"number": 2, "problem_hi": "'पत्र' पढ़ें।", "answer": "पत्र"}]}
                          for lvl in ("progressor", "proficient")}}
    W.apply_writing_sheets(lit, {"progressor": "L2.3.1", "proficient": "L2.6.2"}, "r1_literacy")
    pr, pf = lit["worksheets"]["progressor"], lit["worksheets"]["proficient"]
    check("an observed word-reading sheet (L2.3.1) loses the passage and the bank's comprehension question; a comprehension one (L2.6.2) keeps both",
          pr["passage_block"] is None and [x["problem_hi"] for x in pr["problems"]] == ["'पत्र' पढ़ें।"] and pf["passage_block"] and len(pf["problems"]) == 2)

    print("\nthe checks catch what is wrong")
    old = copy.deepcopy(N0)
    W.apply_writing_sheets(old, {"beginner": "N0.1.1"}, "numeracy")
    iss = W.check_writing_sheets(old, {"beginner": "N0.1.1"}, "numeracy")
    check("the RECORDED N0.1.1 plan: marked practice, left as it is, and reported (no task to watch)", old["worksheets"]["beginner"]["practice"] is True
          and old["worksheets"]["beginner"]["problems"] == N0["worksheets"]["beginner"]["problems"] and any("no observation task" in i for i in iss), iss)
    check("...and its giveaway items: 'चित्र: 4 लाल गेंद, 3 पीली गेंद … लाल कितनी?' -> 'लाल 4, पीली 3' states its own answer",
          any("problem 1: the question states its own answer (लाल 4, पीली 3)" in i for i in iss), iss)
    q = copy.deepcopy(p)
    q["worksheets"]["beginner"]["observe"]["look_for"]["partial_hi"] = ""
    for blk in q["rotation_schedule"]["blocks"]:
        if blk.get("teach_group") == "beginner":
            blk["talking_points"]["you_do_hi"] = "बोर्ड से सवाल कॉपी करें। मैं हर बच्चे का काम देखूँगा/देखूँगी।"
    q["worksheets"]["beginner"]["problems"][0]["matches"] = []
    iss = W.check_writing_sheets(q, {"beginner": "N0.1.1"}, "numeracy")
    check("missing look-for level, a You Do naming none of the materials, 'हर बच्चे', a grid matching nothing", any("missing for partial" in i for i in iss)
          and any("names none of the task's materials" in i for i in iss) and any("«हर बच्चे»" in i for i in iss) and any("no cell that matches" in i for i in iss), iss)

    print("\nthe printed sheet and the photo")
    html = render_worksheet(p, "beginner", "N0.1.1", "छाँटना", "sorting", "numeracy", str(TODAY))
    check("the grid's numbered cells, the two boxes क / ख, the bars, 'बोर्ड पर बनाने के लिए', and the practice note", html.count('class="symbol-cell"') == 14
          and html.count('class="compare-box"') == 2 and html.count('class="bar"') == 2 and "बोर्ड पर बनाने के लिए" in html
          and 'data-kind="observed-practice"><strong>यह अभ्यास है; जाँच बच्चों को काम करते देखकर होगी।</strong>' in html)
    check("...what the teacher looks for is NEVER printed on the child's sheet", LOOK["achieved_hi"] not in html and LOOK["not_yet_hi"] not in html)
    check("...no answer box under a structured item", html.count("उत्तर (Ans)") == 0, html.count("उत्तर (Ans)"))
    check("the photo way: an observed sheet is practice (vision_spec), and review_service refuses it before any AI call",
          W.vision_spec(b) == {"kind": "observed", "practice": True} and "the skill is checked by watching the children" in open(os.path.join(HERE, "..", "app", "services", "review_service.py"), encoding="utf-8").read())


async def flow_observed():
    print("\nthrough plan generation: N0.1.1 (the AI is a fake)")
    db = await _scratch.connect()
    levels = {1: "beginner", 2: "beginner", 3: "progressor", 4: "progressor", 5: "progressor", 6: "proficient", 7: "proficient"}
    teacher_id, school = await _scratch.make_class(db, {r: (lv, lv) for r, lv in levels.items()}, grade="grade_1")
    reply = observed_shape(N0)
    seen = {}

    class Fake:
        async def create(self, **kw):
            seen.setdefault("prompt", kw["messages"][0]["content"])
            return NS(content=[NS(type="text", text=json.dumps(reply, ensure_ascii=False))], stop_reason="end_turn", usage=NS(input_tokens=6000, output_tokens=9000))
    real_client = anthropic.AsyncAnthropic
    anthropic.AsyncAnthropic = lambda **kw: NS(messages=Fake())
    try:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            await plan_service.generate_dainik_yojana(db, teacher_id, "N0.1.1", "numeracy", TODAY)
        row = await db.fetchrow("SELECT plan_content, groups_snapshot FROM daily_plans WHERE teacher_id = $1 AND plan_date = $2 AND domain_id = 'numeracy'", teacher_id, TODAY)
        pc = json.loads(row["plan_content"]) if isinstance(row["plan_content"], str) else row["plan_content"]
        snap = json.loads(row["groups_snapshot"]) if isinstance(row["groups_snapshot"], str) else row["groups_snapshot"]
        beg = (snap.get("beginner") or {}).get("target")
        check("(the fixture: the Beginners are on an observed skill)", W.sheet_kind(beg, "numeracy") == "observed", beg)
        check("the prompt carries the OBSERVED-SKILL TASKS rules and the exact watching sentence", "### OBSERVED-SKILL TASKS" in seen.get("prompt", "") and W.WATCH_SENTENCE in seen.get("prompt", ""))
        wb = pc["worksheets"]["beginner"]
        check("the stored Beginner sheet: observed, practice, the task kept, the grid's answer computed", wb.get("sheet_kind") == "observed" and wb.get("practice") is True
              and wb["observe"]["task_hi"].startswith("पत्तियों") and wb["problems"][0]["answer"] == "4 (खाने 1, 3, 5, 8)", wb["problems"][0].get("answer"))
        check("the generation log names the observed sheet", "observed task, practice sheet" in out.getvalue())
        from app.services import review_service
        try:
            await review_service.analyse_worksheet_photos(db, teacher_id, TODAY, "numeracy", "N0.1.1", "beginner", [b"not a photo"])
            refused = ""
        except LookupError as e:
            refused = str(e)
        except Exception as e:          # anything else means it got past the refusal (towards the AI)
            refused = f"{type(e).__name__}"
        check("a photo of the observed Beginners' sheet is refused BEFORE any AI call, with the way to record instead", "checked by watching the children" in refused and "Mark A / PA / NA" in refused, refused)
    finally:
        anthropic.AsyncAnthropic = real_client
        await _scratch.remove_class(db, teacher_id, school)
        await db.close()


def unit_observed_real_runs():
    print("\nthe first real observed runs (14 Nov)")
    bars = [{"item_type": "compare_bars", "a": a, "b": b, "ask": "longer", "problem_hi": "जो पट्टी लंबी है, उस पर ✓ लगाएँ।"} for a, b in ((6, 9), (5, 13), (4, 8), (7, 10))]
    ws = {"observe": {"task_hi": "तीन चीज़ें एक सिरा बराबर करके रखें", "local_materials_hi": ["तीलियाँ", "पेंसिलें"],
                      "look_for": {"achieved_hi": "सही क्रम", "partial_hi": "सिरा भूलता है", "not_yet_hi": "तुलना नहीं कर पाता"}}, "problems": bars}
    W._apply_observed("progressor", ws, "N1.4.1", "numeracy")
    answers = [p["answer"] for p in ws["problems"]]
    check("four bar items that were all 'ख' now alternate (a child cannot guess the pattern), each still computed from its own bars",
          answers == ["ख", "क", "ख", "क"] and all(("क" if p["a"] > p["b"] else "ख") == p["answer"] for p in ws["problems"]), answers)
    plan = {"rotation_schedule": {"blocks": [{"teach_group": "progressor", "talking_points": {"you_do_hi": "बच्चे अपनी तीलियों/पेंसिलों की तीन जोड़ियाँ बनाकर तुलना करें। " + W.WATCH_SENTENCE}}]},
            "worksheets": {"progressor": ws}}
    check("'तीलियों/पेंसिलों' names 'तीलियाँ, पेंसिलें' (the exact phrase was too strict)", not any("names none of the task's materials" in i for i in W.check_writing_sheets(plan, {"progressor": "N1.4.1"}, "numeracy")))
    plan["rotation_schedule"]["blocks"][0]["talking_points"]["you_do_hi"] = "हर जोड़ी को 10 या अधिक मिली-जुली चीज़ें दें। " + W.WATCH_SENTENCE
    check("...but 'मिली-जुली चीज़ें' names nothing, and is still flagged", any("names none of the task's materials" in i for i in W.check_writing_sheets(plan, {"progressor": "N1.4.1"}, "numeracy")))
    check("the prompt asks for the materials to be NAMED in the You Do", "NAME them in the You Do" in W.prompt_section({"progressor": "N1.4.1"}, "numeracy"))


def unit_photo_pre_judgment():
    print("\nthe photo test of 15 Nov: no first judgment any more")
    from app.services.review_service import pre_judgment_or_none
    check("an empty or unknown first judgment is stored as none (the database accepts only advance / reteach / not_sure / NULL: '' broke the save after the AI call)",
          pre_judgment_or_none("") is None and pre_judgment_or_none(None) is None and pre_judgment_or_none("x") is None and pre_judgment_or_none("reteach") == "reteach")


def unit_wrong_group():
    print("\nphotos sent under the wrong group's card (15 Nov: Progressor sheets as the Beginners' gave '0%' and 'Re-teach')")
    from app.services.review_service import wrong_group
    groups = [{"label": "beginner", "roll_numbers": [1, 2, 101, 102]}, {"label": "progressor", "roll_numbers": [103, 107, 201, 205, 301, 302]},
              {"label": "proficient", "roll_numbers": [303, 304]}]
    check("all five rolls are Progressors' (the test of 15 Nov) -> the Progressors, with those rolls", wrong_group([301, 201, 107, 205, 103], "beginner", groups) == ("progressor", [103, 107, 201, 205, 301]))
    check("the right group -> no guard", wrong_group([301, 201, 107], "progressor", groups) is None)
    check("one stray sheet among the group's own -> no guard (it is only flagged, as before)", wrong_group([103, 107, 201, 1], "progressor", groups) is None)
    check("rolls not in the class or unreadable -> no guard (the existing notices say so)", wrong_group([999, "?", None], "beginner", groups) is None)
    import vision_analysis
    src = open(os.path.join(HERE, "..", "..", "prompts", "vision_analysis.py"), encoding="utf-8").read()
    check("with nobody assessed, no group accuracy and no recommendation (it said 0% and Re-teach)", "if group_problem_total == 0:" in src and "ai_rec, group_accuracy = None, None" in src)


def unit_photo_topic_and_names():
    print("\nthe photo test of 15 Nov: the task's topic reaches the AI; the mistakes are shown by name")
    from vision_analysis import build_vision_prompt
    rec = json.load(open(os.path.join(HERE, "..", "..", "db", "seeds", "sample_plans", "L2.7.2.json"), encoding="utf-8"))
    w = rec["worksheets"]["progressor"]
    spec = W.vision_spec(w)
    check("the main task carries the sheet's topic; the extra task only its own words (it named 'मनपसंद खेल', not 'मेरा गाँव')",
          spec["tasks"][0]["topic_hi"] == "मेरा गाँव" and all(t["topic_hi"] == "" for t in spec["tasks"][1:]), spec["tasks"])
    vp = build_vision_prompt("progressor", "L2.7.2", "x", w["problems"], [], [1], domain_id="r1_literacy", writing=spec)
    check("the AI is told what the task asks and that 'on the topic' means THIS topic (it had marked a cricket sentence as on topic)",
          "Problem 1 asks: «अपने गाँव या मोहल्ले पर" in vp and "the topic is «मेरा गाँव»" in vp and "on the topic\" means about THIS topic" in vp)
    src = open(os.path.join(HERE, "..", "app", "services", "review_service.py"), encoding="utf-8").read()
    check("the result carries what each mistake means (the knowledge base's names), for the screen to show beside the code",
          'summary["misconception_names"] = {m["id"]: {"hi": m.get("name_hi")' in src)


def unit_writing_task_caps_level():
    print("\nrule (b), 15 Nov: on a writing sheet the main writing task caps the level")
    from vision_analysis import cap_by_writing_task as cap
    sheet = lambda met, text="x": [{"number": 1, "checklist_met": met, "extracted_answer": text}, {"number": 2, "is_correct": True}]
    check("sheet E of the photo test: one off-topic sentence (1 of 5 points), three short items right: 'partly' becomes 'not yet'",
          cap("partially_achieved", sheet([False, False, True, False, False])) == "not_achieved")
    check("half or more of the points but not all: at most 'partly' (even when the short items would make it 'achieved')",
          cap("achieved", sheet([True, True, True, False, False])) == "partially_achieved" and cap("partially_achieved", sheet([True, True, False, False, True])) == "partially_achieved")
    check("every point met: no cap", cap("achieved", sheet([True] * 5)) == "achieved")
    check("a blank task: 'not yet'", cap("partially_achieved", sheet([False] * 5, "")) == "not_achieved")
    check("a sheet with no writing task (maths, reading): the level as it was", cap("achieved", [{"number": 1, "is_correct": True}]) == "achieved")
    src = open(os.path.join(HERE, "..", "..", "prompts", "vision_analysis.py"), encoding="utf-8").read()
    check("...and it is applied to every child's level", "status = cap_by_writing_task(status, child_result.get('problems') or [])" in src)


if __name__ == "__main__":
    unit_writing_task_caps_level()
    unit_photo_topic_and_names()
    unit_wrong_group()
    unit_photo_pre_judgment()
    unit()
    unit_fluency()
    unit_fluency_you_do()
    unit_observed()
    unit_observed_real_runs()
    asyncio.run(flow_observed())
    asyncio.run(flow())
    asyncio.run(flow_orf_sample())
    print(f"\n{'ALL OK' if not failures else str(len(failures)) + ' FAILED'}")
    sys.exit(1 if failures else 0)
