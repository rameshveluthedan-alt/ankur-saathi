"""
scripts/translate_library.py (English medium, step 4): what is sent, how the English is put back, the checks, and a whole batch collected
through a fake batch API and a fake model (no network, no database, no cost). The English pieces go to a temporary folder.

    python backend/tests/test_translate_library.py
"""
import asyncio
import json
import pathlib
import re
import sys
import tempfile
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts"), str(ROOT / "prompts")]
import translate_library as tl

DEV = re.compile(r"[ऀ-ॿ]")
failures = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def fake_english(hindi: dict) -> dict:
    """An 'English' for each string that keeps its numbers and has no Devanagari (what a good reply looks like to the checks)."""
    return {p: "English text " + " ".join(re.findall(r"\d+", h)) for p, h in hindi.items()}


# ── what is sent ──
content = {"title_hi": "हासिल का जोड़", "title_en": "Adding with carry", "steps": ["बोर्ड पर 34 + 28 लिखें", {"say_hi": "देखो 62"}], "n": 5, "note": "plain"}
s = tl.strings_of(content)
check("strings: a _hi with an English twin is not sent", "title_hi" not in s)
check("strings: list items and nested fields are sent by path", s == {"steps[0]": "बोर्ड पर 34 + 28 लिखें", "steps[1].say_hi": "देखो 62"}, s)
check("strings: the library's check notes are not sent", tl.strings_of({"checks": {"warnings": ["दस"]}, "a": "क"}) == {"a": "क"})
c2 = json.loads(json.dumps(content))
tl.set_path(c2, "steps[1].say_hi", "Look: 62")
check("set_path: a nested list path", c2["steps"][1]["say_hi"] == "Look: 62")

# ── the checks ──
hindi = {"a": "बोर्ड पर 34 + 28 = 62 लिखें", "b": "५ आम"}
check("checks: a good reply passes", tl.check_strings(hindi, {"a": "Write 34 + 28 = 62 on the board", "b": "5 mangoes"}) == [])
r = tl.check_strings(hindi, {"a": "Write 34 + 28 on the board", "b": "5 मैंगो"})
check("checks: a lost number and Hindi left are caught", any("numbers lost" in x and "62" in x for x in r) and any("Hindi left" in x for x in r), r)
check("checks: '10-10 के बंडल' is one 10 ('bundles of 10 each')", tl.check_strings({"p": "8 बंडल (10-10 के) और 13 खुली छड़ियाँ"}, {"p": "8 bundles (of 10 each) and 13 loose sticks"}) == [])
check("checks: a real range keeps both numbers", tl.check_strings({"p": "सवाल 1-3 हल करें"}, {"p": "Solve questions 1 to"}) != [])
check("checks: Devanagari digits count as numbers", tl.check_strings({"b": "५ आम"}, {"b": "five mangoes"}) != [])
check("checks: a missing and an added path", any("missing" in x for x in tl.check_strings(hindi, {"a": "34 28 62", "c": "x"})) and any("added" in x for x in tl.check_strings(hindi, {"a": "34 28 62", "b": "5", "c": "x"})))
check("checks: a reply that is not an object", tl.check_strings(hindi, ["x"]) != [])

# ── reading a reply ──
check("reply: plain JSON", tl.parse_reply('{"K": {"a": "x"}}') == {"K": {"a": "x"}})
check("reply: wrapped in a ```json fence (5 replies of the full run)", tl.parse_reply('```json\n{"K": {"a": "x"}}\n```') == {"K": {"a": "x"}})
check("reply: text after the object is ignored, the first object judged", tl.parse_reply('{"K": {"a": "x"}}\n\nCorrection: I must not add keys. Here is the full {"K": {}}') == {"K": {"a": "x"}})
check("reply: a fence with no closing line", tl.parse_reply('```json\n{"K": {"a": "x"}}') == {"K": {"a": "x"}})
check("reply: not JSON at all", tl.parse_reply("Sorry, I cannot") is None)

# ── the English piece ──
rec = {"format": 1, "key": "K", "skill_id": "N2.3.2", "content": content, "checks": {"ok": True}, "cost_usd": 0.1, "review_status": "ai_drafted"}
out, reasons = tl.english_piece(rec, {"steps[0]": "Write 34 + 28 on the board", "steps[1].say_hi": "Look: 62"})
check("piece: the English is in, the twin filled the title, nothing Hindi left", reasons == [] and out["content"]["title_hi"] == "Adding with carry"
      and not DEV.search(json.dumps(out["content"], ensure_ascii=False)), (reasons, out["content"]))
check("piece: marked English, translated, and the Hindi record untouched", out["medium"] == "en" and out["review_status"] == "ai_translated" and rec["content"]["title_hi"] == "हासिल का जोड़")
_, reasons = tl.english_piece(rec, {"steps[0]": "Write 34 + 28 on the board"})
check("piece: a string not translated is caught", reasons and "Hindi left" in reasons[0], reasons)

# ── the real library: requests ──
pieces = tl.source_pieces({"N2.3.2"})
check("source: N2.3.2 has its 18 pieces (the 3 lessons with no domain in the manifest included)", len(pieces) == 18 and sum(1 for p in pieces if p[1] == "teach") == 3, len(pieces))
check("source: every maths piece of the library", len(tl.source_pieces()) == 455, len(tl.source_pieces()))
cs = tl.chunks(pieces)
sizes = [sum(len(v) for pc in c for v in tl.strings_of(json.loads(pc[3].read_text(encoding="utf-8"))["content"]).values()) for c in cs]
check("chunks: every piece once, no request over the limit unless it is one piece", sorted(pc[0] for c in cs for pc in c) == sorted(p[0] for p in pieces)
      and all(n <= tl.CHUNK_CHARS or len(c) == 1 for n, c in zip(sizes, cs)), sizes)
text, payload = tl.request_text(cs[0])
check("request: the user message is the JSON of the Hindi strings by piece", json.loads(text) == payload and all(DEV.search(v) for p in payload.values() for v in p.values()))
pr = tl.params(text)
check("request: Opus 5.5 at low effort, the rules as the system prompt", pr["model"] == "claude-opus-5-5" and pr["output_config"] == {"effort": "low"} and "ONE name for each thing" in pr["system"])
check("estimate: the whole library is a few dollars with the batch discount", 3 < tl.estimate_usd(568891, 119) < 10, tl.estimate_usd(568891, 119))


# ── a whole batch, collected through fakes ──
class FakeHTTP:
    def __init__(self, results):
        self.results, self.posted = results, None

    async def post(self, url, headers=None, json=None):
        self.posted = json
        return SimpleNamespace(status_code=200, json=lambda: {"id": "msgbatch_test"}, text="")

    async def get(self, url, headers=None):
        if url.endswith("/msgbatch_test"):
            return SimpleNamespace(json=lambda: {"processing_status": "ended", "results_url": "https://results"})
        return SimpleNamespace(text="\n".join(self.results))


class FakeMessages:
    def __init__(self):
        self.calls = []

    async def create(self, **kw):
        self.calls.append(kw)
        req = json.loads(kw["messages"][0]["content"].split("\n\nThe last translation")[0])
        reply = {k: fake_english(v) for k, v in req.items()}
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(reply))], usage=SimpleNamespace(input_tokens=1000, output_tokens=800))


class FakeDB:
    def __init__(self):
        self.rows = []

    async def execute(self, sql, *a):
        if "INSERT INTO ai_usage" in sql:
            self.rows.append(a)

    async def fetchval(self, sql, *a):                  # the meter asks whether the cache columns exist
        return True


async def run_batch():
    with tempfile.TemporaryDirectory() as tmp:
        tl.OUT = pathlib.Path(tmp) / "library_en"
        man = tl.load_manifest()
        small = [c for c in tl.chunks(tl.source_pieces({"N2.3.2"}))][:2]
        http = FakeHTTP([])
        bid = await tl.submit(small, man, "sk-test", max_usd=5, http=http, log=lambda *a: None)
        posted = http.posted["requests"]
        results = []
        broken_key = None
        for r in posted:
            req = json.loads(r["params"]["messages"][0]["content"])
            reply = {k: fake_english(v) for k, v in req.items()}
            if broken_key is None:                                  # one piece comes back with a lost number: it is asked again by a normal call
                broken_key = sorted(reply)[0]
                p0 = sorted(reply[broken_key])[0]
                reply[broken_key][p0] = "English text with no numbers"
            results.append(json.dumps({"custom_id": r["custom_id"], "result": {"type": "succeeded", "message": {
                "content": [{"type": "text", "text": json.dumps(reply)}], "stop_reason": "end_turn", "usage": {"input_tokens": 5000, "output_tokens": 4000}}}}))
        http.results = results
        msgs = FakeMessages()
        db = FakeDB()
        lines = []
        counts = await tl.collect(db, man, "sk-test", max_usd=5, http=http, anthropic_client=SimpleNamespace(messages=msgs), log=lines.append)
        n = sum(len(c) for c in small)
        check("batch: submitted once, one request per chunk, with custom ids", bid == "msgbatch_test" and len(posted) == len(small) and all(r["custom_id"].startswith("t") for r in posted))
        check("batch: every piece ok in the end", counts.get("ok") == n and not counts.get("failed_checks"), (counts, lines[-3:]))
        check("batch: the piece with a lost number was asked again ONCE, told why", len(msgs.calls) == 1 and "numbers lost" in msgs.calls[0]["messages"][0]["content"]
              and man["pieces"][broken_key]["status"] == "ok", (len(msgs.calls), lines))
        check("batch: every call metered (the batch replies and the retry)", len(db.rows) == len(posted) + 1, len(db.rows))
        files = list(tl.OUT.rglob("*.json"))
        check("batch: one English file per piece, and the manifest", len([f for f in files if f.name != "MANIFEST.json"]) == n and (tl.OUT / "MANIFEST.json").is_file())
        rec = json.loads(next(f for f in files if f.name != "MANIFEST.json").read_text(encoding="utf-8"))
        check("batch: an English piece has no Hindi, says medium en, and remembers its Hindi source", not DEV.search(json.dumps(rec["content"], ensure_ascii=False))
              and rec["medium"] == "en" and rec["translation"]["source_sha"] and rec["checks"]["ok"])
        check("batch: the manifest says collected; a second plan has nothing left to send", man["batches"][0]["status"] == "collected"
              and len(tl.plan({"N2.3.2"}, man, log=lambda *a: None)) == len(tl.chunks(tl.source_pieces({"N2.3.2"}))) - len(small))
        check("batch: the Hindi library is untouched", not any(str(tl.SRC) in str(f) for f in files))
        rc = tl.recheck(man, log=lambda *a: None)
        check("recheck: every English piece still ok", rc.get("ok") == n, rc)
        # reapply: the batch replies again (no call); the one that lost a number keeps its retry's English
        before = json.loads((tl.OUT / man["pieces"][broken_key]["kind"] / f"{broken_key}.json").read_text(encoding="utf-8"))
        calls_before, cost_before = len(msgs.calls), sum(p["cost_usd"] for p in man["pieces"].values())
        ra = await tl.reapply(man, "msgbatch_test", "sk-test", http=http, log=lambda *a: None)
        after = json.loads((tl.OUT / man["pieces"][broken_key]["kind"] / f"{broken_key}.json").read_text(encoding="utf-8"))
        check("reapply: the good replies applied again, the failing one kept as it was, no call, no cost",
              ra.get("ok") == n - 1 and ra.get("kept as it was") == 1 and len(msgs.calls) == calls_before and before["content"] == after["content"]
              and abs(sum(p["cost_usd"] for p in man["pieces"].values()) - cost_before) < 1e-9, ra)


asyncio.run(run_batch())

if failures:
    print(f"\nFAILED: {len(failures)}")
    sys.exit(1)
print("\nALL OK")
