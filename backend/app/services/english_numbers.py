"""
English number names, 0 to 999 (1 Dec 2026, for English-medium plans): the show-me checks (cfu.has_number: an answer written 'forty-seven') and the
worksheet label check (diagnostic_fit.numbers_of: 'Write fourteen in digits') read them, as they read the Hindi names (hindi_numbers) in a Hindi plan.
'forty-seven' and 'forty seven'; 'one hundred and five' and 'one hundred five'. Plain Python.
"""
import re

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_ONE_VAL = {w: i for i, w in enumerate(ONES)}
_TEN_VAL = {w: i * 10 for i, w in enumerate(TENS) if w != "_"}
_WORD = re.compile(r"[a-z]+", re.I)


def _below_100(k: int) -> str:
    if k < 20:
        return ONES[k]
    t, o = divmod(k, 10)
    return TENS[t] + (rf"[\s-]+{ONES[o]}" if o else "")


def name_re(n):
    """The English name of n as a whole-word pattern, or None outside 0 to 999."""
    if not isinstance(n, int) or isinstance(n, bool) or n < 0 or n > 999:
        return None
    h, r = divmod(n, 100)
    if not h:
        return re.compile(rf"\b{_below_100(r)}\b", re.I)
    return re.compile(rf"\b{ONES[h]}\s+hundred" + (rf"(?:\s+and)?\s+{_below_100(r)}" if r else "") + r"\b", re.I)


def name(n: int) -> str:
    """The English name of n (0 to 999), written as a worksheet writes it: 'twenty-four', 'one hundred and five'."""
    h, r = divmod(n, 100)
    t, o = divmod(r, 10)
    low = ONES[r] if r < 20 else TENS[t] + (f"-{ONES[o]}" if o else "")
    return low if not h else f"{ONES[h]} hundred" + (f" and {low}" if r else "")


def has_name(text, n) -> bool:
    rx = name_re(n)
    return bool(rx and rx.search(str(text or "")))


def values(text) -> set:
    """Every number written in English words in the text: {47} for 'Write forty-seven in digits', {305} for 'three hundred and five'."""
    out, cur, seen = set(), 0, False
    gap_ok = re.compile(r"^(?:[\s-]+|\s+and\s+)$", re.I)
    s, prev_end = str(text or ""), None

    def close():
        if seen:
            out.add(cur)

    for m in _WORD.finditer(s):
        w = m.group().lower()
        joined = prev_end is not None and seen and gap_ok.match(s[prev_end:m.start()] or "") is not None
        if w in _ONE_VAL or w in _TEN_VAL or (w == "hundred" and joined):
            if not joined:
                close()
                cur, seen = 0, False
            if w == "hundred":
                cur = (cur or 1) * 100
            elif w in _TEN_VAL and cur % 100 == 0:
                cur += _TEN_VAL[w]
            elif w in _ONE_VAL and cur % 10 == 0 and (cur % 100 == 0 or _ONE_VAL[w] < 10):
                cur += _ONE_VAL[w]
            else:                                   # 'twelve seven': two numbers side by side
                close()
                cur = _TEN_VAL.get(w, _ONE_VAL.get(w, 0))
            seen = True
            prev_end = m.end()
        elif w == "and" and seen:
            continue                                # 'one hundred and five': the 'and' is part of the number
        else:
            close()
            cur, seen, prev_end = 0, False, None
    close()
    return out
