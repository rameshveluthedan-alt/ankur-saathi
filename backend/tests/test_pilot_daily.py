"""
The pilot day report (scripts/pilot_daily.py, 26 Nov): it only READS, it never prints a child's roll number or name, and it runs on the database. The run uses a transaction-free
connection and only SELECTs, so it needs no clean-up.

    python backend/tests/test_pilot_daily.py --env-file backend/.env
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "pilot_daily.py"
failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


text = SCRIPT.read_text(encoding="utf-8")
# the SQL only: every string in the script that holds a SELECT (the triple-quoted queries and the one-line ones)
queries = [q for q in re.findall(r'f?"""(.*?)"""|f?"(SELECT[^"]*)"', text, flags=re.S) for q in q if "SELECT" in q]
sql = " ".join(queries)
check("the script has queries to check", len(queries) >= 8, str(len(queries)))
check("the script reads only: no INSERT, UPDATE, DELETE, DROP, ALTER, CREATE or TRUNCATE statement among its SQL", not re.search(r"(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE)", sql), sql[:200])
code_only = "\n".join(l for l in text.splitlines() if not l.strip().startswith(("#", '"""')))
check("no roll number or child_names column is selected (children are counted, never named)", not re.search(r"\b(roll_number|school_roll|child_names)\b", code_only), "")

env = [] if "--env-file" not in sys.argv else ["--env-file", str(pathlib.Path(sys.argv[sys.argv.index("--env-file") + 1]).resolve())]
r = subprocess.run([sys.executable, str(SCRIPT), *env, "--include-demo"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=str(ROOT / "backend"),
                   env={**os.environ, "ANTHROPIC_API_KEY": os.environ.get("ANTHROPIC_API_KEY", "dummy"), "PYTHONUTF8": "1"})
out = r.stdout
check("it runs on the database and exits 0", r.returncode == 0, (r.stderr or out)[-400:])
for n, title in ((1, "Accounts"), (2, "Plans made today"), (3, "AI use today"), (4, "Review work today"), (5, "Class summary"), (6, "To follow up")):
    check(f"section {n} ({title}) is printed", re.search(rf"^{n}\. {title}", out, flags=re.M) is not None, out[:200])
check("a day with no activity still reports (a date with nothing in it)", subprocess.run([sys.executable, str(SCRIPT), *env, "--include-demo", "--date", "2020-01-01"], capture_output=True, text=True,
      encoding="utf-8", errors="replace", timeout=120, cwd=str(ROOT / "backend"), env={**os.environ, "ANTHROPIC_API_KEY": "dummy", "PYTHONUTF8": "1"}).returncode == 0)
r2 = subprocess.run([sys.executable, str(SCRIPT), *env, "--school", "NO-SUCH-SCHOOL"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=str(ROOT / "backend"),
                    env={**os.environ, "ANTHROPIC_API_KEY": "dummy", "PYTHONUTF8": "1"})
check("an unknown school says there is nothing to report on", r2.returncode == 0 and "No accounts to report on" in r2.stdout, r2.stdout[-200:] + r2.stderr[-200:])
check("the output holds no 'roll' column", "Roll" not in out.split("\n")[0] and not re.search(r"\broll[ _]?(no|number)\b", out, flags=re.I), "")

print()
print("ALL PASSED" if not failures else f"{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
