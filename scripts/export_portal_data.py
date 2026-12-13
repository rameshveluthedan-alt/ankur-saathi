#!/usr/bin/env python3
"""
The data behind the Ankur Saathi portal's explorer, as one JSON file: the skill ladder (101 skills, their links, each group's skill, recorded mistakes,
the AI-proposed NIPUN codes), the anchor scenes in use, and the counts the portal quotes. Curriculum data only: no child, teacher or school.
READ-ONLY: it reads the database and the block library.

    python scripts/export_portal_data.py --env-file backend/.env -o portal/data.json
"""
import argparse
import asyncio
import json
import sys
from datetime import date
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "backend")]
import anchor_common as ac
from app.services import group_skills

LIB, LIB_EN = ROOT / "db" / "seeds" / "library", ROOT / "db" / "seeds" / "library_en"
GRADE = {"balvatika": 0, "grade_1": 1, "grade_2": 2, "grade_3": 3}


def _setting(key, root):
    f = root / "setting" / f"{key}.json"
    return json.loads(f.read_text(encoding="utf-8"))["content"] if f.is_file() else None


async def build(args):
    db = await ac.connect(args)
    try:
        comps = await db.fetch("SELECT * FROM competencies WHERE is_active IS NOT FALSE")
        strand = {}
        if await db.fetchval("SELECT to_regclass('subdomains') IS NOT NULL"):
            cols = {r["column_name"] for r in await db.fetch("SELECT column_name FROM information_schema.columns WHERE table_name = 'subdomains'")}
            nm = "name_en" if "name_en" in cols else ("name" if "name" in cols else None)
            if nm:
                strand = {r["id"]: r[nm] for r in await db.fetch(f"SELECT id, {nm} FROM subdomains")}
        links = await db.fetch("SELECT competency_id, prerequisite_id, prerequisite_type FROM competency_prerequisites")
        mis = await db.fetch("SELECT id, competency_id, name_hi, name_en, severity, frequency FROM misconceptions ORDER BY competency_id, sort_order, id")
        counts = {t: await db.fetchval(f"SELECT COUNT(*) FROM {t}") for t in ("misconceptions", "intervention_templates", "tlm_references", "reading_passages")}
        skills = []
        for c in comps:
            sid = c["id"]
            beg, pro = await group_skills.derived_beginner_id(db, sid), await group_skills.derived_proficient_id(db, sid)
            bridged = bool(await group_skills.curated_bridge(db, sid))
            skills.append(dict(
                id=sid, subject="maths" if sid.startswith("N") else "hindi", grade=GRADE.get(c["grade_level"], 9), strand=strand.get(c["subdomain_id"], c["subdomain_id"]),
                hi=c["name_hi"], en=c["name_en"], mode=c["assessment_modality"], order=c["sort_order"],
                hard=sorted(l["prerequisite_id"] for l in links if l["competency_id"] == sid and l["prerequisite_type"] == "hard"),
                soft=sorted(l["prerequisite_id"] for l in links if l["competency_id"] == sid and l["prerequisite_type"] == "soft"),
                next=sorted(l["competency_id"] for l in links if l["prerequisite_id"] == sid and l["prerequisite_type"] == "hard"),
                beginners=beg, proficients=pro, bridged=bridged,
                mistakes=[{"hi": m["name_hi"], "en": m["name_en"]} for m in mis if m["competency_id"] == sid],
                nipun=list(c["nipun_codes"] or []), nipun_match=c["nipun_match"], nipun_status=c["nipun_review_status"]))
    finally:
        await db.close()
    skills.sort(key=lambda s: (s["subject"] != "maths", s["grade"], s["strand"] or "", s["order"] or 0, s["id"]))
    bank = json.loads((LIB / "BANK.json").read_text(encoding="utf-8"))["quick_plan_settings"]
    scenes = []
    for key in bank:
        hi, en = _setting(key, LIB), _setting(key, LIB_EN)
        if hi:
            scenes.append({"key": key, "subject": "maths" if key.startswith("numeracy") else "hindi", "hi": hi.get("title_hi"),
                           "en": (en or {}).get("title_hi") or hi.get("title_en"), "board_hi": hi.get("board_hi"), "board_en": (en or {}).get("board_hi")})
    pieces = lambda root: sum(1 for p in root.rglob("*.json") if p.parent != root)
    out = {"as_of": date.today().isoformat(), "skills": skills, "scenes": scenes,
           "counts": {"skills": len(skills), "maths": sum(s["subject"] == "maths" for s in skills), "hindi": sum(s["subject"] == "hindi" for s in skills),
                      "links_hard": sum(l["prerequisite_type"] == "hard" for l in links), "links_soft": sum(l["prerequisite_type"] == "soft" for l in links),
                      "bridges": sum(s["bridged"] for s in skills), "scenes": len(scenes), "library_hi": pieces(LIB), "library_en": pieces(LIB_EN), **counts}}
    p = Path(args.out)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {p} ({p.stat().st_size // 1024} KB): {out['counts']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", required=True)
    ac.add_db_args(ap)
    asyncio.run(build(ap.parse_args()))


if __name__ == "__main__":
    main()
