"""
Can a worksheet question actually catch the mistake it is labelled with? (30 Nov 2026, from the review of the pilot's N1.2.3 plans: 48 and 81 were labelled
as the teen-number mistake N1.2.3-M2, and neither sheet had a number from 11 to 19.)

`clean_worksheet_diagnostics` (plan_service) already clears a label that is not a mistake of the group's OWN skill. This module checks the next thing: whether
the question's numbers can show that mistake at all. Each rule below says, from the numbers alone, whether a child making the mistake would get THIS question
wrong in the way the mistake describes. A question that cannot show it keeps its place on the sheet; only its label is cleared, so the review does not read a
right answer as "no mistake" and a wrong one as the wrong mistake.

A rule answers True (it can), False (it cannot) or None (cannot tell from the text: a word problem, an unusual layout). Only False clears a label, and a
question is judged by EVERY number it mentions or answers, so a doubtful case is left alone. A mistake with no rule here is never touched.
Plain Python: no database, no model. Used by the live plan (plan_service) and the block library's checks (library_pieces).
"""
import re

from app.services import english_numbers, plan_language
from app.services import hindi_numbers as hn
from app.services.answer_keys import _PLAIN, _kind

_DIV = re.compile(r"^\s*(\d{1,4})\s*[÷/]\s*(\d{1,3})\s*(?:=\s*(?:_+|\?|□)?\s*)?(?:\([^)]*\))?\s*$")
_TENS_ONES = [re.compile(r"(\d)\s*दहा\S*[\s,]*(\d)\s*इका"), re.compile(r"दहा\S*\s*(\d)[\s,]*इका\S*\s*(\d)")]
_TENS_ONES_EN = [re.compile(r"(\d)\s*tens?\b[\s,and]*(\d)\s*ones?\b", re.I), re.compile(r"\btens?\s*:?\s*(\d)[\s,and]*ones?\s*:?\s*(\d)", re.I)]     # '4 tens, 6 ones', 'tens 4, ones 9'


def numbers_of(p: dict) -> set:
    """Every whole number the question is about: numerals and Hindi number words in its text, and its answer (a plain number,
    '4 दहाई, 6 इकाई' or 'दहाई 4, इकाई 9' as 46 / 49, '300 + 50 + 2' as 352)."""
    text = str(p.get("problem_hi") or "")
    ans = str(p.get("answer") if p.get("answer") is not None else "").replace(",", "").strip()
    found = {v for v, _, _ in hn.numerals(text)} | {ph["value"] for ph in hn.phrases(text)}
    if ans.isdigit():
        found.add(int(ans))
    for rx in _TENS_ONES + (_TENS_ONES_EN if plan_language.is_english() else []):
        m = rx.search(ans)
        if m:
            found.add(int(m.group(1)) * 10 + int(m.group(2)))
    if plan_language.is_english():              # an English-medium plan (1 Dec): 'Write forty-seven in digits'
        found |= english_numbers.values(text)
    parts = re.fullmatch(r"\s*(\d+)(?:\s*\+\s*(\d+))+\s*", ans)
    if parts:
        found.add(sum(int(x) for x in re.findall(r"\d+", ans)))
    return found


def _sum(p):
    """(a, kind, b) for a plain sum, difference or product, else None."""
    m = _PLAIN.match(str(p.get("problem_hi") or ""))
    return (int(m.group(1)), _kind(m.group(2)), int(m.group(3))) if m else None


def _any(p, test):
    nums = numbers_of(p)
    if not nums:
        return None
    return any(test(n) for n in nums)


def _two_digit_order_matters(n):          # reversing the digits gives a different, readable number: 13 / 31, 42 / 24 (not 33, not 20 / 02)
    return 10 <= n <= 99 and n % 10 != 0 and n // 10 != n % 10


def _arith(p, kind, test):
    s = _sum(p)
    if s is None:
        return None
    a, k, b = s
    return k == kind and test(a, b)


def _div(p, test):
    m = _DIV.match(str(p.get("problem_hi") or ""))
    return test(int(m.group(1)), int(m.group(2))) if m else None


# mistake id -> (what the question needs, rule)
RULES = {
    "N0.2.3-M1": ("a 6 or a 9 in it", lambda p: _any(p, lambda n: n < 100 and bool(set(str(n)) & {"6", "9"}))),
    "N0.2.3-M2": ("a 2 or a 5 in it", lambda p: _any(p, lambda n: n < 100 and bool(set(str(n)) & {"2", "5"}))),
    "N1.2.3-M1": ("a two-digit number whose digits differ and are not 0 (13, 42; not 33 or 20)", lambda p: _any(p, _two_digit_order_matters)),
    "N1.2.3-M2": ("a teen number, 11 to 19", lambda p: _any(p, lambda n: 11 <= n <= 19)),
    "N1.2.4-M2": ("a two-digit number whose digits differ and are not 0, so swapping tens and ones shows", lambda p: _any(p, _two_digit_order_matters)),
    "N2.2.2-M1": ("a three-digit number with 0 in the tens place (305, 906)", lambda p: _any(p, lambda n: 100 <= n <= 999 and (n // 10) % 10 == 0)),
    "N1.3.1-M3": ("an addition whose total is more than 10", lambda p: _arith(p, "add", lambda a, b: a + b > 10)),
    "N2.3.2-M1": ("an addition that carries from the ones", lambda p: _arith(p, "add", lambda a, b: a % 10 + b % 10 >= 10)),
    "N2.3.2-M2": ("an addition that carries from the ones", lambda p: _arith(p, "add", lambda a, b: a % 10 + b % 10 >= 10)),
    "N2.3.2-M3": ("an addition that carries from the ones", lambda p: _arith(p, "add", lambda a, b: a % 10 + b % 10 >= 10)),
    "N2.3.2-M4": ("an addition that carries from the ones", lambda p: _arith(p, "add", lambda a, b: a % 10 + b % 10 >= 10)),
    "N3.3.1-M1": ("an addition that carries twice (ones and tens)", lambda p: _arith(p, "add", lambda a, b: a % 10 + b % 10 >= 10 and (a // 10) % 10 + (b // 10) % 10 + 1 >= 10)),
    "N2.3.4-M1": ("a subtraction that borrows (the top ones digit is smaller)", lambda p: _arith(p, "sub", lambda a, b: a % 10 < b % 10)),
    "N2.3.4-M2": ("a subtraction that borrows (the top ones digit is smaller)", lambda p: _arith(p, "sub", lambda a, b: a % 10 < b % 10)),
    "N2.3.4-M3": ("a two-digit subtraction that does NOT borrow (borrowing anyway shows)", lambda p: _arith(p, "sub", lambda a, b: a >= 10 and b >= 10 and a % 10 >= b % 10)),
    "N3.3.4-M1": ("a multiplication whose ones carry (23 x 4: 3 x 4 = 12)", lambda p: _arith(p, "mul", lambda a, b: max(a, b) >= 10 and (max(a, b) % 10) * min(a, b) >= 10)),
    "N3.3.5-M2": ("a division with a remainder", lambda p: _div(p, lambda a, b: b > 0 and a % b != 0)),
}


def fits(p: dict, mistake_id: str):
    """True / False / None (no rule, or the text cannot tell)."""
    rule = RULES.get(mistake_id)
    if rule is None or not isinstance(p, dict):
        return None
    try:
        return rule[1](p)
    except Exception:           # an odd question is "cannot tell", never a crash
        return None


def check_diagnostic_fit(plan: dict) -> list:
    """Clear, in place, every worksheet label whose question cannot show that mistake. Returns one line per label cleared."""
    log = []
    for g, ws in ((plan or {}).get("worksheets") or {}).items():
        if not isinstance(ws, dict):
            continue
        for p in ws.get("problems") or []:
            mid = p.get("diagnostic_for_misconception") if isinstance(p, dict) else None
            if isinstance(mid, str) and fits(p, mid) is False:
                p["diagnostic_for_misconception"] = None
                log.append(f"{g} problem {p.get('number')} ({str(p.get('problem_hi'))[:40]!r} = {p.get('answer')!r}) cannot show {mid}: it needs {RULES[mid][0]}: label cleared")
    return log


def missing_diagnostics(plan: dict, wanted: dict) -> list:
    """For the warnings: a group whose skill has a checkable mistake that NO question on its sheet can show any more. wanted = {group: [mistake ids of its skill]}."""
    out = []
    for g, ids in (wanted or {}).items():
        ws = ((plan or {}).get("worksheets") or {}).get(g)
        if not isinstance(ws, dict):
            continue
        probs = [p for p in ws.get("problems") or [] if isinstance(p, dict)]
        for mid in ids or []:
            if mid in RULES and probs and not any(fits(p, mid) for p in probs):
                out.append(f"worksheets.{g}: no question can show {mid} (it needs {RULES[mid][0]})")
    return out
