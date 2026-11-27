"""
The server names the oldest app build it still accepts (26 Nov, MIN_CLIENT_BUILD): every answer carries X-Min-Client-Build, so a phone running an old copy of the app is asked to
update (pwa/src/services/version.js). The default, 0, means no limit and no header. No database (the health route needs none), no model.

    python backend/tests/test_min_client_build.py
"""
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")
import os
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts")]
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
from fastapi.testclient import TestClient
from app import main as app_main
from app.core.config import Settings

failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   {detail}"))
    if not ok:
        failures.append(name)


real = app_main.get_settings
client = TestClient(app_main.app)

check("the setting exists and defaults to 0 (no limit)", Settings.model_fields["min_client_build"].default == 0)

app_main.get_settings = lambda: types.SimpleNamespace(min_client_build=0)
r = client.get("/health")
check("no limit set: the health answer is normal and has no X-Min-Client-Build", r.status_code == 200 and "x-min-client-build" not in r.headers, str(dict(r.headers)))

app_main.get_settings = lambda: types.SimpleNamespace(min_client_build=202611261030)
r = client.get("/health")
check("a limit set: the answer carries it (the health probe the app makes at opening)", r.status_code == 200 and r.headers.get("x-min-client-build") == "202611261030", str(dict(r.headers)))

check("...and the answer keeps its Content-Length (a streaming middleware once dropped it and stopped the compression)", r.headers.get("content-length") is not None, str(dict(r.headers)))

r = client.get("/api/does-not-exist")
check("...and so does an error answer (a 401/404 must not hide it from an old phone)", r.headers.get("x-min-client-build") == "202611261030", f"{r.status_code} {dict(r.headers)}")

app_main.get_settings = real
print()
print("ALL PASSED" if not failures else f"{len(failures)} FAILED: {failures}")
sys.exit(1 if failures else 0)
