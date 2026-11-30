"""
Stray letters inside Hindi text (30 Nov 2026, from the review of the pilot's plans: "स्트रॉ" with a Korean letter for ट्, and "बोर्D" with a Latin D for ड).
The model sometimes writes a letter of another script inside a Hindi word. A teacher reads it aloud from the phone, or copies it to the board.

Two kinds are found, in every text of a plan (not in keys beginning with "_"):
  1. a Latin letter written INSIDE a Hindi word ("बोर्D"): Latin on its own ("TLM-001", "CWPM", "5 cm") is normal and never touched;
  2. a letter of any other script (Korean, Chinese, Cyrillic, Bengali, Tamil...) anywhere.
Each is repaired when the word can be known: the Hindi words of the block library and the recorded sample plans (and of the plan itself) are the
vocabulary, and the stray letters are replaced by the Hindi letters that make the one word of the vocabulary that fits ("बोर्D" -> "बोर्ड").
When no word, or more than one equally likely word, fits, nothing is changed and a warning names the word, so it is read before teaching.
Plain Python: no database, no model.
"""
import collections
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
_DEV_LETTER = "ऀ-ॣॱ-ॿ꣠-ꣿ‌‍"       # Devanagari letters and signs: not the danda (।॥) or the digits
ALLOWED_OTHER = {"卌"}                                                      # the five-bar tally mark the library uses in data-handling sheets
_WORD = re.compile(rf"[{_DEV_LETTER}A-Za-zÀ-ɏͰ-ϿЀ-ӿঀ-෿ᄀ-ᇿ぀-ヿ㄰-㆏一-鿿가-힯]+")
_DEVWORD = re.compile(rf"[{_DEV_LETTER}]+")
_VOCAB = None


def _is_dev(ch):
    return bool(re.match(rf"[{_DEV_LETTER}]", ch))


def _is_other_script(ch):
    return unicodedata.category(ch).startswith("L") and not _is_dev(ch) and not ch.isascii() and ch not in ALLOWED_OTHER \
        and not ("À" <= ch <= "ɏ")          # accented Latin (café) is Latin


def stray_words(text) -> list:
    """[(start, end, word)] of the words that hold a stray letter."""
    out = []
    for m in _WORD.finditer(str(text or "")):
        w = m.group()
        has_dev = any(_is_dev(c) for c in w)
        if any(_is_other_script(c) for c in w) or (has_dev and re.search(r"[A-Za-z]", w)):
            out.append((m.start(), m.end(), w))
    return out


def vocabulary() -> collections.Counter:
    """The Hindi words of the block library and the recorded sample plans, with how often each is used (read once)."""
    global _VOCAB
    if _VOCAB is None:
        c = collections.Counter()
        for f in list((ROOT / "db" / "seeds" / "library").rglob("*.json")) + list((ROOT / "db" / "seeds" / "sample_plans").glob("*.json")):
            try:
                c.update(_DEVWORD.findall(json.loads(f.read_text(encoding="utf-8")).__repr__()))
            except Exception:
                continue
        _VOCAB = c
    return _VOCAB


def _fix_word(w: str, vocab) -> "str | None":
    """The vocabulary word this one was meant to be: the stray letters replaced by 1 to 4 Hindi letters. None when it cannot be known."""
    runs = [m for m in re.finditer(r"[^" + _DEV_LETTER + r"]+", w)]
    if len(runs) != 1:                      # one stray run only: two or more is a guess
        return None
    pre, post = w[:runs[0].start()], w[runs[0].end():]
    if not (pre or post) or not all(_is_dev(c) for c in pre + post):
        return None
    cands = [(n, v) for v, n in vocab.items() if v.startswith(pre) and v.endswith(post) and 1 <= len(v) - len(pre) - len(post) <= 4]
    if not cands:
        return None
    cands.sort(reverse=True)
    if len(cands) == 1 or cands[0][0] >= 2 * cands[1][0]:
        return cands[0][1]
    return None


def repair_text(text: str, vocab) -> tuple:
    """(new text, [(word, fixed)], [word not repaired])."""
    s, fixed, left = str(text), [], []
    for start, end, w in reversed(stray_words(s)):
        new = _fix_word(w, vocab)
        if new:
            s = s[:start] + new + s[end:]
            fixed.append((w, new))
        else:
            left.append(w)
    return s, fixed[::-1], left[::-1]


def check_plan_script(plan: dict) -> tuple:
    """Repair, in place, every stray letter that can be known; returns (repair lines, warning lines)."""
    vocab = collections.Counter(vocabulary())
    vocab.update(_DEVWORD.findall(json.dumps(plan, ensure_ascii=False)))          # the plan's own words count too
    repairs, warnings = [], []

    def visit(o, path):
        if isinstance(o, dict):
            for k in list(o):
                if str(k).startswith("_"):
                    continue
                v = o[k]
                if isinstance(v, str):
                    o[k] = one(v, f"{path}.{k}")
                else:
                    visit(v, f"{path}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                if isinstance(v, str):
                    o[i] = one(v, f"{path}[{i}]")
                else:
                    visit(v, f"{path}[{i}]")

    def one(text, path):
        if not stray_words(text):
            return text
        new, fixed, left = repair_text(text, vocab)
        repairs.extend(f"{path}: «{a}» -> «{b}»" for a, b in fixed)
        warnings.extend(f"{path}: a letter of another script inside «{w}»: read it before teaching" for w in left)
        return new

    visit(plan, "")
    return repairs, warnings
