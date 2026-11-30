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

# a report about a past day must not say "today" (26 Nov report, read on the 27th)
rp = subprocess.run([sys.executable, str(SCRIPT), *env, "--include-demo", "--date", "2020-01-15"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                    cwd=str(ROOT / "backend"), env={**os.environ, "ANTHROPIC_API_KEY": "dummy", "PYTHONUTF8": "1"})
check("a past date's headings name the date, not 'today'", "Plans made on 15 Jan" in rp.stdout and "AI use on 15 Jan" in rp.stdout and "made today" not in rp.stdout, rp.stdout[:300])
check("a report for today still says 'today'", "Plans made today" in out and "AI use today" in out)

# the two helpers added 27 Nov, on plain data (the live case: PLT001 made two AI plans and then a quick plan; only the last one is kept)
import importlib.util
spec = importlib.util.spec_from_file_location("pilot_daily", SCRIPT)
pd = importlib.util.module_from_spec(spec)
_argv, sys.argv = sys.argv, ["pilot_daily"]
spec.loader.exec_module(pd)
sys.argv = _argv
from datetime import date as _date, datetime as _dt
check("when_label: today vs another day", pd.when_label(_date(2026, 11, 27), _date(2026, 11, 27)) == "today" and pd.when_label(_date(2026, 11, 26), _date(2026, 11, 27)) == "on 26 Nov")
who = {"a": "PLT001", "b": "PLT002"}
notes = pd.replaced_plan_notes([{"teacher_id": "a", "source": "library"}, {"teacher_id": "b", "source": "ai"}], {"a": 2, "b": 1}, who)
check("a teacher with 2 AI calls and no AI plan kept is explained; one with 1 call and 1 plan is not", len(notes) == 1 and notes[0].startswith("PLT001: 2 AI plan call(s), 0 AI plan kept"), str(notes))
check("no note when every AI call left an AI plan", pd.replaced_plan_notes([{"teacher_id": "a", "source": "ai"}], {"a": 1}, who) == [])
check("an account outside the report is never named in the notes", pd.replaced_plan_notes([], {"zzz": 3}, who) == [])
first = _dt(2026, 11, 26, 2, 30, tzinfo=pd.timezone.utc)
ts = [{"id": "a", "school_code": "S1", "must_change_pin": True}, {"id": "b", "school_code": "S1", "must_change_pin": True}, {"id": "c", "school_code": "S1", "must_change_pin": False}]
tp = pd.temporary_password_items(ts, {"a": first, "c": first}, {"a": "PLA001", "b": "PLT009", "c": "PLT003"})
check("a temporary password is flagged only for an account that has signed in and still has it", len(tp) == 1 and tp[0].startswith("PLA001 (S1) signed in (first on 26 Nov)"), str(tp))

wrap = (ROOT / "scripts" / "pilot_report.ps1").read_text(encoding="utf-8")
code_lines = "\n".join(l for l in wrap.splitlines() if not l.strip().startswith("#"))
check("the wrapper runs only the read-only report", "pilot_daily.py" in code_lines and not re.search(r"auth_admin|nightly_reset|ai_usage|INSERT|UPDATE |DELETE ", code_lines), "")
check("the wrapper never writes the password to a file or the screen", not re.search(r"(Set-Content|Out-File|Add-Content)[^\n]*(password|DbPassword)", code_lines, flags=re.I)
      and not re.search(r"Write-Host[^\n]*\$password", code_lines, flags=re.I), "")
check("the wrapper stops the proxy and clears the live settings in a finally block", re.search(r"finally\s*\{[^}]*Stop-Process", wrap, flags=re.S) is not None and "Remove-Item \"Env:$v\"" in wrap, "")
check("the wrapper is ASCII only (Windows PowerShell 5.1 reads a file with no BOM as ANSI)", all(ord(c) < 128 for c in wrap), "")
if os.name == "nt":
    d = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "scripts" / "pilot_report.ps1"), "-DryRun", "-Date", "2026-11-26"],
                       capture_output=True, text=True, timeout=60)
    check("the wrapper's -DryRun runs and contacts nothing", d.returncode == 0 and "DRY RUN" in d.stdout and "--date 2026-11-26" in d.stdout, d.stdout[-200:] + d.stderr[-200:])

print()
print("ALL PASSED" if not failures else f"{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
