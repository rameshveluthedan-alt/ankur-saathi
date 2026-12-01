"""
The class's medium of instruction (1 Dec 2026): per teacher (a teacher is one class), 'hi' (Hindi, the default and every account made before) or
'en' (English). The column is added by the app on first use; the profile carries it; the SCHOOL LEADER sets it for her school's teachers (her own
too) with POST /admin/teachers/{id}/class-medium; the teacher cannot; the operator sets it with auth_admin.py (--medium on create-school /
create-account, and set-medium). The app language (buttons and menus) is separate: on Profile, and the हिं / EN pill only on the sign-in screens.
Uses scratch schools and removes them afterwards.

    cd backend && python tests/test_class_medium.py
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import asyncio
import os
import pathlib
import re
import subprocess
import sys

os.environ["SESSION_SECRET"] = "integration-test-secret"
os.environ["PIN_HASH_ITERATIONS"] = "2000"
os.environ["AUTH_MODE"] = "enforce"
os.environ["SELF_REGISTRATION"] = "true"
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE.parent), str(ROOT / "prompts"), str(ROOT / "scripts")]

from fastapi.testclient import TestClient
from app.main import app
from app.services import class_medium as cm

failures = []


def check(label, ok, extra=""):
    print(f"  {'OK ' if ok else 'FAIL'} {label}{('  ' + str(extra)) if (extra and not ok) else ''}")
    if not ok:
        failures.append(label)


def sql(q, *args, fetch=False):
    async def go():
        import anchor_common as ac
        import argparse
        ap = argparse.ArgumentParser(); ac.add_db_args(ap)
        db = await ac.connect(ap.parse_args([]))
        try:
            return await (db.fetch(q, *args) if fetch else db.execute(q, *args))
        finally:
            await db.close()
    return asyncio.run(go())


def clean():
    sql("DELETE FROM teachers WHERE phone_hash LIKE 'hash_medtest_%' OR phone_hash IN ('ZZM101', 'ZZM102', 'ZZM103')")
    sql("DELETE FROM schools WHERE school_code LIKE 'MEDTEST-%'")


medium_of = lambda code: sql("SELECT class_medium FROM teachers WHERE phone_hash = $1", code, fetch=True)[0]["class_medium"]

print("pure parts")
check("normalise: 'en', ' EN ' -> en; anything else -> hi", cm.normalise("en") == "en" and cm.normalise(" EN ") == "en" and cm.normalise("ta") == "hi" and cm.normalise(None) == "hi")
ddl = (ROOT / "db" / "schema" / "14_class_medium.sql").read_text(encoding="utf-8")
check("the schema file is idempotent and defaults to Hindi", "ADD COLUMN IF NOT EXISTS class_medium TEXT NOT NULL DEFAULT 'hi'" in ddl and "IF NOT EXISTS (SELECT 1 FROM pg_constraint" in ddl)

clean()
H = lambda t: {"Authorization": f"Bearer {t}"}
try:
    with TestClient(app) as c:
        reg = lambda who, school, join=None: c.post("/api/auth/register", json={"phone_hash": f"hash_medtest_{who}", "pin": "482615", "school_code": school,
                                                                             "enrolled_grades": ["grade_1"], "consent_version": "v1", "join_code": join}).json()
        print("the profile, the leader and the teacher")
        L = reg("lead", "medtest-a")                         # the first account of a school is its leader
        T = reg("t1", "medtest-a", L.get("join_code"))
        O = reg("other", "medtest-b")                        # the leader of ANOTHER school
        check("new accounts are Hindi medium (the default), and the profile says so", L.get("class_medium") == "hi" and T.get("class_medium") == "hi", (L, T))
        rows = c.get("/api/admin/teachers", headers=H(L["token"])).json()["teachers"]
        check("the leader's list shows each teacher's medium", {r["code"]: r["class_medium"] for r in rows} == {"hash_medtest_lead": "hi", "hash_medtest_t1": "hi"}
              or all(r.get("class_medium") == "hi" for r in rows), rows)
        r = c.post(f"/api/admin/teachers/{T['teacher_id']}/class-medium", json={"medium": "en"}, headers=H(L["token"]))
        check("the leader sets a teacher's class to English", r.status_code == 200 and r.json().get("class_medium") == "en", r.text[:200])
        check("...the teacher's profile (sign-in and /auth/me) carries it", c.get("/api/auth/me", headers=H(T["token"])).json().get("class_medium") == "en"
              and c.post("/api/auth/login", json={"phone_hash": "hash_medtest_t1", "pin": "482615"}).json().get("class_medium") == "en")
        r = c.post(f"/api/admin/teachers/{L['teacher_id']}/class-medium", json={"medium": "en"}, headers=H(L["token"]))
        check("the leader sets her own class too", r.status_code == 200 and c.get("/api/auth/me", headers=H(L["token"])).json().get("class_medium") == "en", r.text[:200])
        r = c.post(f"/api/admin/teachers/{L['teacher_id']}/class-medium", json={"medium": "hi"}, headers=H(T["token"]))
        check("a teacher cannot set anyone's medium, her own neither (403)", r.status_code == 403
              and c.post(f"/api/admin/teachers/{T['teacher_id']}/class-medium", json={"medium": "hi"}, headers=H(T["token"])).status_code == 403, r.text[:200])
        r = c.post(f"/api/admin/teachers/{T['teacher_id']}/class-medium", json={"medium": "hi"}, headers=H(O["token"]))
        check("another school's leader cannot (404: the teacher does not exist for her)", r.status_code == 404 and medium_of("hash_medtest_t1") == "en", r.text[:200])
        r = c.post(f"/api/admin/teachers/{T['teacher_id']}/class-medium", json={"medium": "ta"}, headers=H(L["token"]))
        check("a medium other than hi or en is refused (400), the setting is kept", r.status_code == 400 and medium_of("hash_medtest_t1") == "en", r.text[:200])
        check("without a session: refused (401)", c.post(f"/api/admin/teachers/{T['teacher_id']}/class-medium", json={"medium": "hi"}).status_code == 401)
        check("the teacher's own route of the first design is gone", c.post("/api/auth/teaching-language", json={"language": "en"}, headers=H(T["token"])).status_code in (404, 405))
        sql("UPDATE teachers SET pin_fixed = TRUE WHERE phone_hash = 'hash_medtest_t1'")
        r = c.post(f"/api/admin/teachers/{T['teacher_id']}/class-medium", json={"medium": "hi"}, headers=H(L["token"]))
        check("a shared demo account (fixed password) is refused: other testers use it", r.status_code == 403 and medium_of("hash_medtest_t1") == "en", r.text[:200])
        events = sql("SELECT detail FROM auth_events e JOIN teachers t ON t.id = e.teacher_id WHERE t.phone_hash = 'hash_medtest_t1' AND e.event = 'class_medium_set'", fetch=True)
        check("each change is logged, with who made it", len(events) == 1 and events[0]["detail"].startswith("en by "), events)
        check("the database refuses any other value (the CHECK constraint)", len(sql("SELECT 1 FROM pg_constraint WHERE conname = 'teachers_class_medium_check'", fetch=True)) == 1)
        check("no account has no value (accounts made before: Hindi)", sql("SELECT count(*) AS n FROM teachers WHERE class_medium IS NULL", fetch=True)[0]["n"] == 0)

    print("the operator's script")
    env = {**os.environ, "PYTHONUTF8": "1"}
    run = lambda *a: subprocess.run([sys.executable, str(ROOT / "scripts" / "auth_admin.py"), *a, *(["--env-file", str(HERE.parent / ".env")] if (HERE.parent / ".env").exists() else [])],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=str(ROOT), env=env)
    r = run("create-school", "--school", "MEDTEST-C", "--leader", "ZZM101", "--teachers", "ZZM102", "--medium", "en")
    check("create-school --medium en: the leader's and the teachers' classes are English medium", r.returncode == 0 and medium_of("ZZM101") == "en" and medium_of("ZZM102") == "en", (r.stdout + r.stderr)[-300:])
    check("...and the script says so next to each temporary password", r.stdout.count("(English medium)") == 2, r.stdout[-300:])
    r = run("create-account", "--school", "MEDTEST-C", "--code", "ZZM103")
    check("create-account without --medium: Hindi (a mixed school)", r.returncode == 0 and medium_of("ZZM103") == "hi", r.stderr[-200:])
    r = run("set-medium", "--code", "ZZM103", "--medium", "en")
    check("set-medium changes one class", r.returncode == 0 and "ZZM103's class is now English medium" in r.stdout and medium_of("ZZM103") == "en", r.stdout + r.stderr[-200:])
    r = run("set-medium", "--code", "NOSUCH", "--medium", "en")
    check("set-medium on an unknown code: says so, changes nothing", r.returncode != 0 and "No account" in (r.stdout + r.stderr))
finally:
    clean()

print("the app")
src = lambda p: (ROOT / "pwa" / "src" / p).read_text(encoding="utf-8")
acc = src("screens/AccountScreen.jsx")
check("the sign-in starts an English-medium class's teacher in English (and only the sign-in)", "startLanguageFor(profile.class_medium)" in src("screens/LoginScreen.jsx")
      and "startLanguageFor" not in src("App.jsx"))
check("startLanguageFor only moves Hindi to English, never the other way", re.search(r"medium === 'en' && getLang\(\) === 'hi'", src("services/language.js")) is not None)
check("Profile: the class medium is shown to every teacher, the leader changes it in her list (with a confirmation)",
      'data-testid="class-medium"' in acc and "adminSetClassMedium(t.teacher_id, medium)" in acc and "window.confirm" in acc[acc.index("const changeMedium"):acc.index("const changeMedium") + 600])
check("Profile: no teacher's own medium switch is left", "teaching" not in acc and "setTeachingLanguage" not in src("services/api.js"))
check("Profile: the app language, each option in its own script, says plans follow the class's medium",
      "App language" in acc and "'हिन्दी'" in acc and "'English'" in acc and "Lesson plans follow your class's medium" in acc)

print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'ALL OK'}")
sys.exit(1 if failures else 0)
