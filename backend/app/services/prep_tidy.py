"""
The plan's materials list (prep_hi), tidied by code (30 Nov 2026, from the review of the pilot's plans: a quick plan listed 14 lines, with the sticks, the
board, the chalk and the slates two or three times each, and "keep a copy of the worksheet for each child" in a class with no printer).

  tidy_prep(lines, has_printer, has_worksheets) -> (lines, log)

1. With no printer, a line about printing or copying worksheets goes, and one line says the questions go on the board (unless a line already says so).
2. The everyday things (board, chalk, duster, slates, notebooks, pencils) are said ONCE, in one line at the end, instead of in many small lines.
3. Two lines that say the same thing in other words (the same numbers, nearly the same words: "दस-दस छड़ियों के 5 बंडल और 9 खुली छड़ियाँ तैयार रखें" and
   "10-10 छड़ियों के 5 बंडल और 9 खुली छड़ियाँ (दिखाने के लिए)") become one: the longer, which says more. Lines with different numbers are never merged
   (a teacher's kit and a pair kit are different things).
Nothing else is reworded. Plain Python: no database, no model.
"""
import re

from app.services import plan_language          # the plan's language (1 Dec): the two fixed lines in English for an English-medium plan

_PRINT = re.compile(r"वर्कशीट\S*\s+की\s+(?:एक\s+)?(?:प्रति|प्रतियाँ|कॉपी|फ़ोटोकॉपी|फोटोकॉपी)|प्रिंट|फ़ोटोकॉपी|फोटोकॉपी|\bprint|\bphotocop", re.IGNORECASE)
_SAYS_BOARD = re.compile(r"प्रिंटर\s+नहीं|बोर्ड\s+पर\s+(?:लिख|उतार)|बोलकर|board-copy"
                         r"|\bno\s+printer|\bon\s+the\s+board|\bonto\s+the\s+board", re.IGNORECASE)          # English: an English-medium plan (1 Dec)
NO_PRINTER_LINE = "प्रिंटर नहीं है: वर्कशीट के सवाल कक्षा से पहले बोर्ड पर लिख लें; बच्चे अपनी कॉपी या स्लेट में उतारेंगे।"
BASICS_LINE = "बोर्ड, चॉक और डस्टर; हर बच्चे के लिए स्लेट या कॉपी और पेंसिल।"
NO_PRINTER_LINE_EN = "No printer: write the worksheet questions on the board before class; the children copy them into their notebooks or onto slates."
BASICS_LINE_EN = "Board, chalk and duster; a slate or notebook and a pencil for every child."

_BASIC = {"बोर्ड", "चॉक", "चाक", "डस्टर", "स्लेट", "कॉपी", "कापी", "पेंसिल", "पेन्सिल", "चॉक-बोर्ड", "पन्ना", "पन्ने", "कागज़", "रबर"}
# words that carry no thing of their own: who it is for, and the verbs of preparing
_FILLER = {"हर", "बच्चे", "बच्चों", "बच्चा", "के", "की", "का", "लिए", "एक", "और", "या", "व", "पर", "से", "में", "को", "है", "हैं", "हो", "भी",
           "अपनी", "अपने", "अपना", "पास", "तैयार", "रखें", "रख", "लें", "ले", "बनाएँ", "बनाकर", "बना", "पहले", "पहले-से", "कक्षा", "दिखाने",
           "दिखाने के", "रहे", "लगा", "लगाएँ", "जहाँ", "हों", "हो", "दो", "चार", "जोड़ी", "जोड़ियों", "शिक्षक", "शिक्षिका", "बड़ा", "बड़े", "साफ़"}
_NUMWORD = {"दस-दस": "10-10", "दस": "10", "बीस": "20", "पाँच": "5", "नौ": "9"}


def _tokens(line: str) -> list:
    s = str(line or "")
    for w, d in _NUMWORD.items():
        s = re.sub(rf"(?<!\S){re.escape(w)}(?!\S)", d, s)
    s = re.sub(r"\([^)]*\)", " ", s)                         # "(दिखाने के लिए)", "(TLM-001)": a note, not the thing
    return [t for t in re.split(r"[\s,।:;.!?()'\"‘’“”]+", s) if t]


def _numbers(line: str) -> tuple:
    return tuple(sorted(re.findall(r"\d+", " ".join(_tokens(line)))))


def _core(line: str) -> set:
    return {t for t in _tokens(line) if t not in _FILLER and not t.isdigit() and not re.fullmatch(r"[\d\-–]+", t)}


def _is_basic(line: str) -> bool:
    core = {part for t in _core(line) for part in t.split("-") if part}          # "कॉपी-पेंसिल", "चॉक-बोर्ड"
    core -= _FILLER
    return bool(core) and core <= _BASIC and not re.search(r"\d", line)


def _same(a: str, b: str) -> bool:
    if _numbers(a) != _numbers(b):
        return False
    ca, cb = _core(a), _core(b)
    if len(ca) < 2 or len(cb) < 2:
        return False
    return len(ca & cb) / len(ca | cb) >= 0.75


def tidy_prep(lines, has_printer: bool, has_worksheets: bool = True):
    log, out = [], []
    basics_seen = False
    for line in lines or []:
        if not isinstance(line, str) or not line.strip():
            continue
        if not has_printer and _PRINT.search(line) and not _SAYS_BOARD.search(line):
            log.append(f"dropped (no printer): {line[:60]!r}")
            continue
        if _is_basic(line):
            basics_seen = True
            log.append(f"folded into the everyday line: {line[:60]!r}")
            continue
        twin = next((i for i, kept in enumerate(out) if _same(kept, line)), None)
        if twin is not None:
            keep = line if len(line) > len(out[twin]) else out[twin]
            log.append(f"merged: {out[twin][:50]!r} + {line[:50]!r}")
            out[twin] = keep
            continue
        out.append(line)
    if not has_printer and has_worksheets and not any(_SAYS_BOARD.search(l) for l in out):
        out.append(plan_language.t(NO_PRINTER_LINE, NO_PRINTER_LINE_EN))
        log.append("added: the questions go on the board (no printer)")
    if basics_seen:
        out.append(plan_language.t(BASICS_LINE, BASICS_LINE_EN))
    return out, log


def tidy_plan_prep(plan: dict, has_printer: bool) -> list:
    """tidy_prep on plan['prep_hi'], in place. Returns the log."""
    if not isinstance(plan, dict) or not isinstance(plan.get("prep_hi"), list):
        return []
    has_ws = bool(plan.get("worksheets"))
    plan["prep_hi"], log = tidy_prep(plan["prep_hi"], has_printer, has_ws)
    return log
