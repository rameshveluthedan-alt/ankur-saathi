"""
English medium, step 4 (2 Dec 2026): an English-medium class's quick and offline maths plans come from the English library (db/seeds/library_en,
made by scripts/translate_library.py), and a Hindi class's from the Hindi one, unchanged. The test builds its OWN English library in a temporary
folder (every maths piece, each Hindi word replaced by an English one, numbers and sums kept), so it does not depend on the real translation run.
Lab database (scratch classes); no AI call.

    python backend/tests/test_english_library.py
"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
import asyncio
import contextlib
import io
import json
import os
import pathlib
import re
import sys
import tempfile
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend" / "tests"), str(ROOT / "backend"), str(ROOT / "prompts"), str(ROOT / "scripts")]
import _scratch                                   # the test switches (LIBRARY_FALLBACK=0: turned on below)
from app.services import class_medium, library_assembler as la, plan_language, plan_service
import translate_library as tl

DEV = re.compile(r"[ऀ-ॿ]")
DAY = date(2026, 12, 14)
failures = []


def check(label, ok, extra=""):
    print(("OK   " if ok else "FAIL ") + label + (f"  ({extra})" if extra and not ok else ""))
    if not ok:
        failures.append(label)


def build_english_library(out: pathlib.Path, skip_skill: str = None) -> int:
    """Every 'ok' maths piece, its Hindi words replaced by 'word' (numbers, sums and quotes kept), written as translate_library would."""
    man = {"format": 1, "medium": "en", "pieces": {}, "batches": []}
    n = 0
    for key, kind, skill, path in tl.source_pieces():
        if skill_skip(skill, skip_skill):
            continue
        rec = json.loads(path.read_text(encoding="utf-8"))
        english = {p: re.sub(r"[ऀ-ॿ]+", "word", h) for p, h in tl.strings_of(rec["content"]).items()}
        out_rec, reasons = tl.english_piece(rec, english)
        assert not reasons, (key, reasons)
        f = out / kind / f"{key}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(out_rec, ensure_ascii=False), encoding="utf-8")
        man["pieces"][key] = {"kind": kind, "skill_id": skill, "status": "ok"}
        n += 1
    (out / "MANIFEST.json").write_text(json.dumps(man), encoding="utf-8")
    return n


def skill_skip(skill, skip):
    return skip is not None and skill == skip


def hindi_in(obj) -> list:
    """Paths of strings with Devanagari (the library's check notes aside)."""
    return sorted(tl.strings_of(obj))


async def main():
    tmp = pathlib.Path(tempfile.mkdtemp())
    n = build_english_library(tmp)
    check("a test English library: every maths piece", n == len(tl.source_pieces()), n)
    real_en = la.ROOT_EN
    la.ROOT_EN = tmp
    la._INDEX.clear()

    # the assembler alone
    check("root_for: an English plan reads the English library, a Hindi one the Hindi", la.root_for("en") == tmp and la.root_for("hi") == la.ROOT)
    with plan_language.using("en"):
        check("root_for with no medium: the plan being built decides", la.root_for() == tmp)
    check("version: the English library has its own (the phone prepares again when a class's medium changes)", la.version(tmp) != la.version(la.ROOT))

    db = await _scratch.connect()
    levels = {r: (lvl, lvl) for r, lvl in zip(range(1, 10), ["beginner"] * 3 + ["progressor"] * 3 + ["proficient"] * 3)}
    t_en, s_en = await _scratch.make_class(db, levels, grade="grade_2")
    t_hi, s_hi = await _scratch.make_class(db, levels, grade="grade_2")
    os.environ["LIBRARY_FALLBACK"] = "1"
    try:
        await class_medium.set_medium(db, t_en, "en")
        for i, (skill, mins) in enumerate((("N2.3.2", 60), ("N1.2.3", 45), ("N3.3.1", 90))):
            with contextlib.redirect_stdout(io.StringIO()):
                r = await plan_service.generate_dainik_yojana(db, t_en, skill, "numeracy", DAY.replace(day=14 + i), session_minutes=mins, source="library", store=False)
            plan = r["plan"]
            left = hindi_in(plan)
            check(f"{skill} {mins} min: an English quick plan, built from the English library", plan.get("medium") == "en" and (plan.get("library") or {}).get("review_status") == "ai_translated")
            check(f"{skill} {mins} min: no Hindi anywhere in it (the pieces, the scripts, the 'other groups' lines, the notes)", not left, left[:6])
            check(f"{skill} {mins} min: no 'Hindi in an English-medium plan' warning", not any("Hindi in an English-medium plan" in w for w in r["validation_warnings"]),
                  [w for w in r["validation_warnings"] if "Hindi" in w][:3])
        blocks = plan["rotation_schedule"]["blocks"]
        trans = next((b for b in blocks if b.get("type") == "transition"), {})
        teach = next(b for b in blocks if b.get("type") == "teach")
        check("the transition script and the 'other groups' lines are the code's English", trans.get("script_hi", "").startswith("Stop your work, please.")
              and re.match(r"(Beginners|Progressors|Proficients): ", teach.get("other_groups_hi", "")), (trans.get("script_hi"), teach.get("other_groups_hi", "")[:40]))
        expl = {i["id"]: i for i in plan["explainability"]["items"]}
        check("'How this plan was made' says the pieces were translated by AI and checked", "translated from Hindi by AI" in expl["library"]["body_hi"])

        print("a Hindi-medium class, the same day: the Hindi library, unchanged")
        with contextlib.redirect_stdout(io.StringIO()):
            rh = await plan_service.generate_dainik_yojana(db, t_hi, "N2.3.2", "numeracy", DAY, session_minutes=60, source="library", store=False)
        check("a Hindi quick plan from the Hindi library", "medium" not in rh["plan"] and rh["plan"]["library"]["review_status"] == "ai_drafted")
        check("...its teach blocks are Hindi", DEV.search(json.dumps(rh["plan"]["rotation_schedule"], ensure_ascii=False)) is not None)

        print("Hindi literacy stays Hindi in an English-medium class")
        with contextlib.redirect_stdout(io.StringIO()):
            rl = await plan_service.generate_dainik_yojana(db, t_en, "L2.5.1", "r1_literacy", DAY, session_minutes=60, source="library", store=False)
        check("a literacy quick plan for the English-medium class is the Hindi one", "medium" not in rl["plan"] and DEV.search(json.dumps(rl["plan"]["rotation_schedule"], ensure_ascii=False)))

        print("a skill whose English pieces are missing: no quick plan, never a Hindi one")
        tmp2 = pathlib.Path(tempfile.mkdtemp())
        build_english_library(tmp2, skip_skill="N2.3.2")
        la.ROOT_EN = tmp2
        la._INDEX.clear()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                await plan_service.generate_dainik_yojana(db, t_en, "N2.3.2", "numeracy", DAY, session_minutes=60, source="library", store=False)
            check("refused (LibraryPlanUnavailable)", False, "a plan was made")
        except plan_service.LibraryPlanUnavailable:
            check("refused (LibraryPlanUnavailable)", True)
    finally:
        os.environ["LIBRARY_FALLBACK"] = "0"
        la.ROOT_EN = real_en
        la._INDEX.clear()
        await _scratch.remove_class(db, t_en, s_en)
        await _scratch.remove_class(db, t_hi, s_hi)
        await db.close()


asyncio.run(main())

# ── the real-model batch for English medium (scripts/batch_generate.py --medium en, step 5): maths only, its own report and plans ──
import argparse
import batch_generate as bg
def bg_args(**kw):
    a = dict(medium="en", domain=None, only=None, save_samples=False, out=None)
    a.update(kw)
    return argparse.Namespace(**a)
a = bg_args()
check("batch en: maths only, its own report and plans folder", bg.english_settings(a) == "" and a.domain == "numeracy"
      and a.out.endswith("batch_results_en.csv") and bg.plans_dir(a).name == "plans_en", (a, bg.plans_dir(a)))
check("batch en: Hindi literacy refused", "maths skills only" in bg.english_settings(bg_args(domain="r1_literacy"))
      and "maths skills only" in bg.english_settings(bg_args(only="N2.3.2,L2.6.1")))
check("batch en: no recorded samples (they are Hindi)", "no recorded samples" in bg.english_settings(bg_args(save_samples=True)))
h = bg_args(medium="hi")
check("batch hi: unchanged (no domain forced, the usual folder)", bg.english_settings(h) == "" and h.domain is None and h.out is None and bg.plans_dir(h).name == "plans")

if failures:
    print(f"\nFAILED: {len(failures)}")
    sys.exit(1)
print("\nALL OK")
