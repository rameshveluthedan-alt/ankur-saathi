"""
Dots in fives (1 Dec 2026, from the review of the pilot's plans: "• • • • • • • •" in one unbroken row is hard for a six-year-old to count from the
board without losing track; groups of five build subitising and cut counting errors).

A row of SIX or more of the same dot (● ○ • ◯ ⚫ ⬤), or of a symbol the sheets count (★ ■ ▲ ◆ ⭐ ...), written with or without spaces between,
is split into groups of five with a wide gap:
    "● ● ● ● ● ● ● ●"  ->  "● ● ● ● ●  ● ● ●"          "●●●●●●●●●●●●"  ->  "●●●●●  ●●●●●  ●●"
The gap is two EM SPACEs (U+2003): ordinary spaces collapse to one on the printed sheet (HTML), an em space does not, and it is plain text on the
phone and in the board text. The number of dots never changes.
Left alone: a row of five or fewer; a row of mixed symbols (a pattern: ● ○ ● ○); answers (compared when marking); a drawn item (item_type,
services/writing_sheets.py lays out its own symbols, in fives too), except its board line; keys beginning with "_". A second pass changes nothing.
Plain Python: no database, no model.
"""
import re

DOTS = "●○•◯⚫⬤★☆■□▲△◆◇⭐"            # the dots, and the symbols the sheets count (compare boxes, pictographs: services/writing_sheets.py SYMBOLS)
GAP = "  "
MIN_RUN = 6
_RUN = re.compile(rf"([{DOTS}])(?:[  ]*\1)+")
SKIP_KEYS = {"answer", "answers", "answer_key", "grid", "symbols", "target", "matches"}


def fives(symbol: str, n: int, sep: str = "") -> str:
    """n symbols in groups of five: fives('●', 8) -> '●●●●●  ●●●'."""
    return GAP.join(sep.join(symbol * min(5, n - i)) for i in range(0, n, 5))


def group_text(text: str) -> str:
    """The text with every run of 6+ identical dots split into fives."""
    def one(m):
        run = m.group()
        dot = m.group(1)
        n = run.count(dot)
        if n < MIN_RUN:
            return run
        return fives(dot, n, " " if run[1] in "  " else "")       # spaced or not, as the first gap was written
    return _RUN.sub(one, str(text))


def group_dots(obj, path: str = "") -> list:
    """Group, in place, every text of a plan (or a sheet). Returns one line per text changed."""
    log = []

    def fix(s, p):
        new = group_text(s)
        if new != s:
            log.append(f"{p}: {sum(1 for _ in _RUN.finditer(s) if _.group().count(_.group(1)) >= MIN_RUN)} row(s) of dots in fives")
        return new

    def visit(o, p):
        if isinstance(o, dict):
            if o.get("item_type"):                     # a drawn item lays out its own symbols; only the line a teacher copies to the board is grouped
                if isinstance(o.get("board_hi"), str):
                    o["board_hi"] = fix(o["board_hi"], f"{p}.board_hi")
                return
            for k in list(o):
                if str(k).startswith("_") or k in SKIP_KEYS:
                    continue
                v = o[k]
                if isinstance(v, str):
                    o[k] = fix(v, f"{p}.{k}")
                else:
                    visit(v, f"{p}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                if isinstance(v, str):
                    o[i] = fix(v, f"{p}[{i}]")
                else:
                    visit(v, f"{p}[{i}]")

    visit(obj, path)
    return log
