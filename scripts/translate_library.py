"""
The maths library in English (English medium, step 4, 2 Dec 2026): every 'ok' numeracy piece of db/seeds/library translated by the AI, checked by
code, and written to db/seeds/library_en/<kind>/<key>.json with its own MANIFEST.json. The Hindi library is never touched.

Only the strings that hold Hindi are sent, as {piece key: {path: Hindi}}: a string whose _en twin already has the English is filled from it by the
code (plan_language.prefer_english_twins), and the library's own check notes ('checks') are not translated. One request per skill (the biggest
skills split), so a skill's words stay the same across its pieces. The checks, per piece: the same paths come back, no Devanagari is left anywhere
in the piece, and every number of each Hindi string is in its English. A piece that fails is asked for again ONCE by a normal call with the reasons
(full price); if it fails again it is marked 'failed_checks' and an English plan for that skill simply has no library piece.

    cd backend
    # what would be sent and what it should cost, no call:
    venv/Scripts/python.exe ../scripts/translate_library.py --env-file .env plan [--skills N2.3.2]
    # half price (Message Batches), REAL and billed, only with the project lead's OK:
    AI_ENABLED=true venv/Scripts/python.exe ../scripts/translate_library.py --env-file .env submit --skills N2.3.2 --max-usd 1
    AI_ENABLED=true venv/Scripts/python.exe ../scripts/translate_library.py --env-file .env collect --max-usd 1      # again until every batch has ended
    # a collected batch's replies again under corrected checks (no call, no cost):
    venv/Scripts/python.exe ../scripts/translate_library.py --env-file .env reapply --batch msgbatch_...
    # the checks again on every English piece (no AI):
    venv/Scripts/python.exe ../scripts/translate_library.py --env-file .env recheck

Every call is metered (kind 'library'; the meter counts batch calls at the normal price: a safe over-estimate). The model: Opus 5.5 at low effort,
chosen on 2 Dec from a side-by-side of four translations of two N2.3.2 pieces (the review in C:/dev/plan_review/translation_compare).
"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
import argparse
import asyncio
import collections
import copy
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "prompts"), str(ROOT / "scripts")]

SRC = ROOT / "db" / "seeds" / "library"
OUT = ROOT / "db" / "seeds" / "library_en"
MODEL = "claude-opus-5-5"
EFFORT = "low"
MAX_TOKENS = 16000
CHUNK_CHARS = 8000                  # Hindi characters per request at most: a skill bigger than this is split (its pieces stay whole)
BATCH_DISCOUNT = 0.5
API = "https://api.anthropic.com/v1/messages/batches"
DEV = re.compile(r"[\u0900-\u097F]")
NUM = re.compile(r"\d+")
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
# measured on the 2 Dec trial (Opus 5.5, low effort): tokens per Hindi character sent, and output tokens (thinking included) per Hindi character
IN_PER_CHAR, OUT_PER_CHAR, PROMPT_TOKENS = 1.0, 0.9, 900

SYSTEM = """You translate parts of a maths lesson library from Hindi into English, for English-medium Grade 1-3 classrooms in India (government and low-fee private schools in Chennai).
You get a JSON object: {piece key: {path: Hindi text}}. Reply with JSON only, the same object with each Hindi text replaced by its English: the same piece keys and the same paths, none added, none removed, none renamed.

Rules:
- Simple Indian English that a Grade 1-3 child and a busy teacher understand: short sentences, everyday words, Indian contexts (rupees and ₹, mangoes, rotis, a bus stop, a village market).
- Keep every number, sum and symbol exactly as written (34 + 28 = 62, ₹10, 1-5, TLM-007). Numbers stay as digits.
- The teacher's lines are short polite instructions to the teacher: 'Write on the board: ...', 'Ask the children: ...', 'Say each sentence twice.' Never the teacher's first person ('I will write'). A note that is not in quotes is about the class, in the third person ('The children finish the rest later at their seats.'). In words spoken to the children, use 'we' ('Today we will ...').
- The groups are the Beginners, the Progressors and the Proficients. Address a group politely: 'Progressors, please come to me.'
- Keep WHERE each thing is written or done exactly as in the Hindi: on the board, in the notebook, on the slate, on the worksheet. 'Copy the sums from the board into your notebook' must never read as writing on the board.
- Use ONE name for each thing, the same in every text: the ones column, the tens column, the hundreds column (इकाई / दहाई / सैकड़ा, and their खाना), the tens-ones box (the drawn place-value box), the carry (हासिल), the answer row (the line of answers on the board that children check against: उत्तर मिलाने वाली पंक्ति, उत्तर मिलाने के लिए), the word problem (शब्द-सवाल), Part 1, Part 2 (भाग).
- Prefer the simplest word: 'altogether' or 'in all' (not 'in total'), 'another basket' (not 'the second basket' when it means another one), 'write the numbers one below the other' (not 'write the sum one below the other'), 'write the answer with its unit: 83 mangoes'.
- Maths words: दहाई = tens, इकाई = ones, सैकड़ा = hundreds, हासिल = carry, उधार = borrow, जोड़ = add / addition, घटाना = subtract, योग = sum / total, अंतर = difference, गुणा = multiply, भाग (in a sum) = divide, तीली / छड़ी = stick, बंडल = bundle, स्वतंत्र अभ्यास = independent practice, सही / गलत = right / wrong.
- Never translate a Hindi idiom word for word: write what an Indian English-medium teacher would say. अपनी जगह पर = at their seats (at your seats); पक्का करना = practise / make sure; दहाई आगे जाती है, हासिल जाता है = one ten is carried to the tens column; सामान्य चक्कर = the usual round of the class.
- Words in quotes are what is said or written for the children: translate them as the children would hear or read them.
- Keep the meaning and the steps exactly; do not add explanations or examples, and do not fix the content: translate what is there.
- Inside a text never use the double quote character ("): use single quotes (' ') to quote. No Hindi and no Devanagari letter anywhere in the reply."""


# ── what to send, and putting the English back ──────────────────────────────

def strings_of(content) -> dict:
    """{path: Hindi} for every string with Devanagari, except one whose X_en twin already has English (the code copies that) and the 'checks' notes."""
    out = {}

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                p = f"{path}.{k}" if path else k
                if isinstance(v, str) and DEV.search(v):
                    twin = o.get(k[:-3] + "_en") if k.endswith("_hi") else None
                    if not (isinstance(twin, str) and twin.strip() and not DEV.search(twin)):
                        out[p] = v
                else:
                    walk(v, p)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                p = f"{path}[{i}]"
                if isinstance(v, str) and DEV.search(v):
                    out[p] = v
                else:
                    walk(v, p)
    walk(content, "")
    return {p: v for p, v in out.items() if not p.startswith("checks")}


_STEP = re.compile(r"([^.\[\]]+)|\[(\d+)\]")


def _steps(path: str) -> list:
    return [int(i) if i else k for k, i in _STEP.findall(path)]


def set_path(obj, path: str, value) -> None:
    steps = _steps(path)
    for s in steps[:-1]:
        obj = obj[s]
    obj[steps[-1]] = value


def _one_each(text: str) -> str:
    """Hindi says 'ten each' by repeating the number: '10-10 के बंडल' is 'bundles of 10 each' in English, ONE 10 (the N2.3.2 trial, 2 Dec: the
    check counted two, failed two right translations, and one retry kept '10-10' to pass)."""
    return re.sub(r"(?<![\d.])(\d+)\s*-\s*\1(?![\d.])", r"\1", text)


def check_strings(hindi: dict, english) -> list:
    """The reasons a reply for ONE piece is not usable (empty = fine): the same paths, no Hindi left, every number kept."""
    if not isinstance(english, dict):
        return ["the reply for this piece is not an object of path -> English"]
    out = []
    missing, extra = [p for p in hindi if p not in english], [p for p in english if p not in hindi]
    if missing:
        out.append(f"paths missing: {missing[:6]}")
    if extra:
        out.append(f"paths added: {extra[:6]}")
    for p, h in hindi.items():
        e = english.get(p)
        if p not in english:
            continue
        if not isinstance(e, str) or not e.strip():
            out.append(f"{p}: empty")
            continue
        if DEV.search(e):
            out.append(f"{p}: Hindi left: {''.join(DEV.findall(e))[:20]}")
        lost = collections.Counter(NUM.findall(_one_each(h.translate(DEV_DIGITS)))) - collections.Counter(NUM.findall(e))
        if lost:
            out.append(f"{p}: numbers lost: {dict(lost)}")
    return out


def english_piece(rec: dict, english: dict) -> tuple:
    """(the English record, reasons). The Hindi record's content with each sent string replaced, then each _hi field given its English twin;
    no Devanagari may be left anywhere in the content."""
    from app.services import plan_language
    content = copy.deepcopy(rec["content"])
    for p, e in english.items():
        set_path(content, p, e)
    with plan_language.using("en"):
        plan_language.prefer_english_twins(content)
    left = sorted(strings_of(content))
    reasons = [f"Hindi left after the twins: {left[:6]}"] if left else []
    out = {k: v for k, v in rec.items() if k not in ("content", "checks", "cost_usd", "review_status", "reviewed_by", "review_notes")}
    out.update(content=content, medium="en", review_status="ai_translated", reviewed_by=None, review_notes=None)
    return out, reasons


# ── the pieces, and the requests ────────────────────────────────────────────

def source_pieces(skills=None) -> list:
    """[(key, kind, skill_id, path)] of every 'ok' numeracy piece (all skills, or the ones named)."""
    man = json.loads((SRC / "MANIFEST.json").read_text(encoding="utf-8"))["pieces"]
    files = {p.stem: p for p in SRC.rglob("*.json") if p.name != "MANIFEST.json"}
    out = []
    for key, e in sorted(man.items()):
        if e.get("status") != "ok" or key not in files:
            continue
        domain, skill = e.get("domain_id"), e.get("skill_id")
        if not domain:                          # 30 teach pieces remade on 21 Nov have no domain in the manifest (nor in their file)
            rec = json.loads(files[key].read_text(encoding="utf-8"))
            skill = skill or rec.get("skill_id")
            domain = rec.get("domain_id") or {"N": "numeracy", "L": "r1_literacy"}.get(str(skill or "")[:1])     # or the skill id says it (N = maths)
        if domain == "numeracy" and (not skills or skill in skills):
            out.append((key, e["kind"], skill, files[key]))
    return out


def source_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def chunks(pieces: list) -> list:
    """[[piece, ...]]: one request per skill; a skill whose Hindi is over CHUNK_CHARS is split (a piece is never split)."""
    by_skill = collections.OrderedDict()
    for pc in pieces:
        by_skill.setdefault(pc[2] or pc[0], []).append(pc)
    out = []
    for group in by_skill.values():
        cur, size = [], 0
        for pc in group:
            n = sum(len(v) for v in strings_of(json.loads(pc[3].read_text(encoding="utf-8"))["content"]).values())
            if cur and size + n > CHUNK_CHARS:
                out.append(cur)
                cur, size = [], 0
            cur.append(pc)
            size += n
        if cur:
            out.append(cur)
    return out


def request_text(chunk: list) -> tuple:
    """(the user message, {key: {path: Hindi}}) for one request. A piece with nothing to translate is left out (it is filled by the twins alone)."""
    payload = {}
    for key, _kind, _skill, path in chunk:
        s = strings_of(json.loads(path.read_text(encoding="utf-8"))["content"])
        if s:
            payload[key] = s
    return json.dumps(payload, ensure_ascii=False, indent=1), payload


def params(text: str) -> dict:
    return {"model": MODEL, "max_tokens": MAX_TOKENS, "system": SYSTEM, "messages": [{"role": "user", "content": text}],
            "output_config": {"effort": EFFORT}}


def custom_id(keys: list) -> str:
    return "t" + hashlib.sha1("|".join(keys).encode("utf-8")).hexdigest()[:24]


def estimate_usd(chars: int, requests: int) -> float:
    from app.services.model_prices import prices_for
    p_in, p_out = prices_for(MODEL)[:2]
    tin, tout = requests * PROMPT_TOKENS + chars * IN_PER_CHAR, chars * OUT_PER_CHAR
    return (tin * p_in + tout * p_out) / 1e6 * BATCH_DISCOUNT


# ── the English manifest ─────────────────────────────────────────────────────

def load_manifest() -> dict:
    f = OUT / "MANIFEST.json"
    man = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"format": 1, "medium": "en", "source": "db/seeds/library", "pieces": {}}
    man.setdefault("batches", [])
    return man


def save_manifest(man: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / "MANIFEST.json.tmp"
    tmp.write_text(json.dumps(man, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(OUT / "MANIFEST.json")


def write_result(man: dict, key: str, kind: str, src: Path, english, cost: float, attempt: str) -> str:
    """Check one piece's reply and write it: 'ok' or 'failed_checks'. The record is written either way (a person can read what failed)."""
    rec = json.loads(src.read_text(encoding="utf-8"))
    hindi = strings_of(rec["content"])
    reasons = check_strings(hindi, english)
    out = None
    if isinstance(english, dict):
        out, more = english_piece(rec, {p: e for p, e in english.items() if p in hindi and isinstance(e, str)})
        reasons += more
    status = "failed_checks" if reasons else "ok"
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old = man["pieces"].get(key) or {}
    total = round(float(old.get("cost_usd") or 0) + cost, 4)
    if out is not None:
        out.update(checks={"ok": not reasons, "fatal": reasons}, translation={"model": MODEL, "effort": EFFORT, "created": now, "attempt": attempt,
                                                                               "source_sha": source_hash(src), "cost_usd": total})
        f = OUT / kind / f"{key}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    man["pieces"][key] = {"kind": kind, "skill_id": rec.get("skill_id"), "domain_id": rec.get("domain_id"), "status": status, "fatal": reasons,
                          "model": MODEL, "cost_usd": total, "source_sha": source_hash(src), "updated": now}
    return status


def parse_reply(text: str):
    """The reply's JSON object. A reply wrapped in a ```json fence is unwrapped first (the full run, 2 Dec: 5 of 119 replies were fenced and were all
    asked again for nothing), and text after the object is ignored (one reply wrote 'Correction: ...' and a second copy: the first is judged)."""
    from app.services.model_json import parse_model_json
    body = (text or "").strip()
    m = re.match(r"^```[a-zA-Z]*\s*\n(.*?)\n?```\s*$", body, re.S) or re.match(r"^```[a-zA-Z]*\s*\n(.*)$", body, re.S)
    if m:
        body = m.group(1).strip()
    start = body.find("{")
    if start > 0:
        body = body[start:]
    try:
        data, _end = json.JSONDecoder().raw_decode(body)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        pass
    try:
        data, _note = parse_model_json(body)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _text_of(content) -> str:
    return "".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def _headers(api_key: str) -> dict:
    return {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}


# ── the commands ─────────────────────────────────────────────────────────────

def plan(skills, man, redo=False, log=print) -> list:
    pieces = [pc for pc in source_pieces(skills) if redo or man["pieces"].get(pc[0], {}).get("status") != "ok"
              or man["pieces"][pc[0]].get("source_sha") != source_hash(pc[3])]
    waiting = {k for b in man["batches"] if b.get("status") != "collected" for ks in b["map"].values() for k in ks}
    pieces = [pc for pc in pieces if pc[0] not in waiting]
    cs = chunks(pieces)
    chars = sum(sum(len(v) for v in strings_of(json.loads(pc[3].read_text(encoding="utf-8"))["content"]).values()) for pc in pieces)
    log(f"{len(pieces)} piece(s) of {len({pc[2] for pc in pieces})} skill(s) to translate, in {len(cs)} request(s); {chars} Hindi characters; "
        f"about ${estimate_usd(chars, len(cs)):.2f} with the Batch API ({MODEL}, effort {EFFORT})" + (f"; {len(waiting)} piece(s) already in an open batch" if waiting else ""))
    return cs


async def submit(cs, man, api_key, max_usd, http=None, log=print):
    if not cs:
        log("Nothing to submit.")
        return None
    chars = sum(len(v) for c in cs for strings in request_text(c)[1].values() for v in strings.values())
    est = estimate_usd(chars, len(cs))
    spent = sum(float(p.get("cost_usd") or 0) for p in man["pieces"].values())
    if spent + est > max_usd:
        log(f"NOT submitted: ${spent:.2f} spent so far + about ${est:.2f} is over the cap ${max_usd}.")
        return None
    reqs, mapping = [], {}
    for c in cs:
        text, payload = request_text(c)
        if not payload:
            continue
        cid = custom_id(sorted(payload))
        mapping[cid] = sorted(payload)
        reqs.append({"custom_id": cid, "params": params(text)})
    import httpx
    client = http or httpx.AsyncClient(timeout=120)
    try:
        r = await client.post(API, headers=_headers(api_key), json={"requests": reqs})
        if r.status_code >= 300:
            log(f"NOT submitted: HTTP {r.status_code}: {r.text[:300]}")
            return None
        batch = r.json()
    finally:
        if http is None:
            await client.aclose()
    man["batches"].append({"id": batch["id"], "model": MODEL, "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "status": "submitted", "requests": len(reqs), "estimate_usd": round(est, 2), "map": mapping})
    save_manifest(man)
    log(f"Submitted batch {batch['id']}: {len(reqs)} request(s), {sum(len(v) for v in mapping.values())} piece(s), about ${est:.2f}. "
        f"Collect with 'collect' (usually within the hour, at most 24 hours).")
    return batch["id"]


async def retry_one(anthropic_client, db, man, key, kind, src, reasons, max_usd, spent, log=print) -> str:
    """ONE normal call (full price) for a piece that failed, told why."""
    from app.services import ai_budget
    from app.services.model_prices import prices_for
    if spent[0] >= max_usd:
        log(f"  {key}: not asked again: ${spent[0]:.2f} spent, the cap is ${max_usd}")
        return "stopped"
    text, payload = request_text([(key, kind, None, src)])
    note = "\n\nThe last translation of this piece was rejected: " + "; ".join(reasons)[:600] + ". Translate it again, keeping every rule."
    resp = await anthropic_client.messages.create(**{k: v for k, v in params(text + note).items() if k != "output_config"},
                                                  extra_body={"output_config": {"effort": EFFORT}})
    p_in, p_out = prices_for(MODEL)[:2]
    c = (resp.usage.input_tokens * p_in + resp.usage.output_tokens * p_out) / 1e6
    spent[0] += c
    await ai_budget.record(db, None, "library", MODEL, resp.usage)
    data = parse_reply("".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")) or {}
    st = write_result(man, key, kind, src, data.get(key), c, "retry")
    log(f"  {key}: asked again: {st} (${c:.3f})")
    return st


async def collect(db, man, api_key, max_usd, http=None, anthropic_client=None, log=print) -> dict:
    """Every submitted batch that has ENDED: each piece checked and written; a failed piece asked again ONCE by a normal call."""
    from app.services import ai_budget
    from app.services.model_prices import prices_for
    import httpx
    client = http or httpx.AsyncClient(timeout=300)
    if anthropic_client is None:
        import anthropic
        anthropic_client = anthropic.AsyncAnthropic(api_key=api_key)
    src = {pc[0]: pc for pc in source_pieces()}
    spent = [sum(float(p.get("cost_usd") or 0) for p in man["pieces"].values())]
    counts = collections.Counter()
    p_in, p_out = prices_for(MODEL)[:2]
    try:
        for b in [b for b in man["batches"] if b.get("status") != "collected"]:
            info = (await client.get(f"{API}/{b['id']}", headers=_headers(api_key))).json()
            if info.get("processing_status") != "ended":
                log(f"Batch {b['id']}: {info.get('processing_status')} ({json.dumps(info.get('request_counts') or {})}); collect again later.")
                continue
            res = await client.get(info["results_url"], headers=_headers(api_key))
            for line in res.text.splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                keys = b["map"].get(item.get("custom_id")) or []
                result = item.get("result") or {}
                data, c = None, 0.0
                if result.get("type") == "succeeded":
                    msg = result["message"]
                    u = msg.get("usage") or {}
                    c = ((u.get("input_tokens") or 0) * p_in + (u.get("output_tokens") or 0) * p_out) / 1e6 * BATCH_DISCOUNT
                    spent[0] += c
                    await ai_budget.record(db, None, "library", MODEL, u)
                    data = parse_reply(_text_of(msg.get("content"))) if msg.get("stop_reason") != "max_tokens" else None
                    if data is None:
                        log(f"  request {item.get('custom_id')} ({len(keys)} piece(s)): the reply could not be read (stop {msg.get('stop_reason')})")
                else:
                    log(f"  request {item.get('custom_id')} ({len(keys)} piece(s)): {result.get('type')}")
                share = c / max(1, len(keys))
                for key in keys:
                    if key not in src:
                        continue
                    _k, kind, _s, path = src[key]
                    st = write_result(man, key, kind, path, (data or {}).get(key), share, "batch")
                    if st != "ok":
                        reasons = man["pieces"][key]["fatal"] or ["no reply for this piece"]
                        log(f"  {key}: failed ({'; '.join(reasons)[:160]}): asked again by a normal call")
                        st = await retry_one(anthropic_client, db, man, key, kind, path, reasons, max_usd, spent, log)
                    counts[st] += 1
                save_manifest(man)
            b["status"] = "collected"
            b["collected"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            save_manifest(man)
    finally:
        if http is None:
            await client.aclose()
    log(f"Collected: {dict(counts)}; the English library has cost ${spent[0]:.2f} so far.")
    return dict(counts)


async def reapply(man, batch_id, api_key, http=None, log=print) -> dict:
    """The replies of a batch already collected, put back under the CURRENT checks (after a check is corrected): no call, no cost. A piece takes
    its batch reply only when that reply passes now; otherwise it keeps what it has (a retry's English, or its failure)."""
    import httpx
    b = next((x for x in man["batches"] if x["id"] == batch_id), None)
    if b is None:
        log(f"No batch {batch_id} in the English manifest.")
        return {}
    src = {pc[0]: pc for pc in source_pieces()}
    client = http or httpx.AsyncClient(timeout=300)
    counts = collections.Counter()
    try:
        info = (await client.get(f"{API}/{batch_id}", headers=_headers(api_key))).json()
        res = await client.get(info["results_url"], headers=_headers(api_key))
        for line in res.text.splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            result = item.get("result") or {}
            data = parse_reply(_text_of(result["message"].get("content"))) if result.get("type") == "succeeded" else None
            for key in b["map"].get(item.get("custom_id")) or []:
                if key not in src:
                    continue
                _k, kind, _s, path = src[key]
                english = (data or {}).get(key)
                rec = json.loads(path.read_text(encoding="utf-8"))
                hindi = strings_of(rec["content"])
                reasons = check_strings(hindi, english)
                if not reasons:
                    reasons = english_piece(rec, {p: e for p, e in english.items() if p in hindi})[1]
                if reasons:
                    counts["kept as it was"] += 1
                    continue
                counts[write_result(man, key, kind, path, english, 0.0, "batch (re-applied)")] += 1
        save_manifest(man)
    finally:
        if http is None:
            await client.aclose()
    log(f"Re-applied batch {batch_id}: {dict(counts)}")
    return dict(counts)


def recheck(man, log=print) -> dict:
    """The checks again on every English piece against its Hindi source (no AI); a changed Hindi piece is marked 'stale'."""
    src = {pc[0]: pc for pc in source_pieces()}
    counts = collections.Counter()
    for key, e in man["pieces"].items():
        f = OUT / e["kind"] / f"{key}.json"
        if key not in src or not f.is_file():
            continue
        rec = json.loads(f.read_text(encoding="utf-8"))
        left = sorted(strings_of(rec["content"]))
        status = "failed_checks" if left else ("stale" if e.get("source_sha") != source_hash(src[key][3]) else "ok")
        e.update(status=status, fatal=[f"Hindi left: {left[:6]}"] if left else [])
        counts[status] += 1
    save_manifest(man)
    log(f"rechecked: {dict(counts)}")
    return dict(counts)


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    import anchor_common as ac
    ac.add_db_args(ap)
    ap.add_argument("command", choices=("plan", "submit", "collect", "reapply", "recheck"))
    ap.add_argument("--batch", help="reapply: the batch id")
    ap.add_argument("--skills", help="comma-separated skill ids (default: every maths skill)")
    ap.add_argument("--max-usd", type=float, default=1.0)
    ap.add_argument("--redo", action="store_true", help="translate again even if 'ok'")
    args = ap.parse_args()
    skills = {s.strip() for s in (args.skills or "").split(",") if s.strip()} or None
    man = load_manifest()
    if args.command == "plan":
        cs = plan(skills, man, args.redo)
        if cs:
            text, _ = request_text(cs[0])
            print(f"\nThe first request ({len(cs[0])} piece(s)), its first 1200 characters:\n{text[:1200]}")
        return
    if args.command == "recheck":
        recheck(man)
        return
    from app.core.config import get_settings
    from app.services import ai_budget
    s = get_settings()
    if not s.anthropic_api_key or s.anthropic_api_key.startswith("sk-dummy") or s.anthropic_api_key == "dummy":
        sys.exit("No real API key in this environment: nothing sent (use 'plan' to see what would be).")
    if args.command == "reapply":                        # reads a batch's results: no call, no cost, no meter
        await reapply(man, args.batch, s.anthropic_api_key)
        return
    db = await ac.connect(args)
    try:
        ai_budget.operator_mode(True)
        await ai_budget.check(db, None, "plan")          # AI_ENABLED, the credit date, the reserve: a stop here costs nothing
        if args.command == "submit":
            await submit(plan(skills, man, args.redo), man, s.anthropic_api_key, args.max_usd)
        else:
            await collect(db, man, s.anthropic_api_key, args.max_usd)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
