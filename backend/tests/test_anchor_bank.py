"""
The anchor bank (db/seeds/library/BANK.json, 30 Nov 2026): quick plans use only its 30 settings (28 from 30 Nov; the fishing pond and the kite contest came back on 14 Dec, redrawn without colour). This checks that the list is sound before a teacher meets it:
every key is a setting of the library that passed its checks, every skill has 2 or more bank settings with a task for it, the quick plan's index holds only
bank settings, the library's version changes with the bank (so phones prepare their offline plans again), and, with the database, that every lesson day
(the three groups' skills) has a bank setting with a task for all three. No model.

    python backend/tests/test_anchor_bank.py [--env-file backend/.env]
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import argparse
import asyncio
import collections
import json
import os
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts"), str(ROOT / "scripts")]
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
from app.services import library_assembler as la

LIB = ROOT / "db" / "seeds" / "library"
failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


bank = json.loads((LIB / "BANK.json").read_text(encoding="utf-8"))
keys = bank["quick_plan_settings"]
man = json.loads((LIB / "MANIFEST.json").read_text(encoding="utf-8"))["pieces"]
print("the list")
check("30 settings, no repeats", len(keys) == 30 and len(set(keys)) == 30, len(keys))
missing = [k for k in keys if not (LIB / "setting" / f"{k}.json").is_file() or (man.get(k) or {}).get("status") != "ok"]
check("every key is a library setting that passed its checks", not missing, missing)
check("13 Maths and 17 Hindi", sum(k.startswith("numeracy__") for k in keys) == 13 and sum(k.startswith("r1_literacy__") for k in keys) == 17)

skills_of = collections.defaultdict(set)
for kind in ("tasks", "tasks_extra"):
    for f in (LIB / kind).glob("*.json"):
        rec = json.loads(f.read_text(encoding="utf-8"))
        if (man.get(rec.get("key")) or {}).get("status") != "ok":
            continue
        for t in (rec.get("content") or {}).get("tasks") or []:
            skills_of[t.get("setting")].add(rec["skill_id"])
all_skills = {s for v in skills_of.values() for s in v}
per = {s: sum(s in skills_of[k] for k in keys) for s in all_skills}
check(f"every skill with a task anywhere ({len(all_skills)}) has 2 or more bank settings", all(n >= 2 for n in per.values()), sorted(s for s, n in per.items() if n < 2))

print("the quick plan uses only the bank")
la._INDEX.clear()
idx = la._load()
check("the index's settings are exactly the bank's", set(idx["setting"]) == set(keys), sorted(set(idx["setting"]) ^ set(keys))[:5])
tmp = pathlib.Path(tempfile.mkdtemp())
try:
    shutil.copy(LIB / "MANIFEST.json", tmp / "MANIFEST.json")
    v_without = la.version(tmp)
    (tmp / "BANK.json").write_text(json.dumps({"quick_plan_settings": keys[:3]}), encoding="utf-8")
    v_with = la.version(tmp)
    check("the library's version changes with the bank (phones prepare their offline plans again)", v_without != v_with and la.version() != v_without)
    check("with no bank file every setting is used (bank_settings is None)", la.bank_settings(pathlib.Path(tempfile.mkdtemp())) is None)
finally:
    shutil.rmtree(tmp, ignore_errors=True)


async def lesson_days(env_file):
    import anchor_common as ac
    from app.services import group_skills as gs
    a = argparse.Namespace(env_file=env_file, db_host=None, db_port=None, db_user=None, db_password=None, db_name=None)
    try:
        db = await ac.connect(a)
    except Exception as e:
        print(f"SKIPPED the lesson-day check: no database ({e.__class__.__name__})")
        return
    try:
        comps = await db.fetch("SELECT c.id, s.domain_id FROM competencies c JOIN subdomains s ON s.id = c.subdomain_id WHERE c.is_active")
        none = []
        for c in comps:
            three = {await gs.derived_beginner_id(db, c["id"]), c["id"], await gs.derived_proficient_id(db, c["id"])}
            if not any(k.startswith(c["domain_id"]) and three <= skills_of[k] for k in keys):
                none.append(c["id"])
        check(f"every lesson day ({len(comps)} skills) has a bank setting with a task for all three groups", not none, none)
    finally:
        await db.close()


ap = argparse.ArgumentParser()
ap.add_argument("--env-file", default=None)
asyncio.run(lesson_days(ap.parse_known_args()[0].env_file))
print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'OK: the anchor bank is sound and the quick plan uses only it'}")
sys.exit(1 if failures else 0)
