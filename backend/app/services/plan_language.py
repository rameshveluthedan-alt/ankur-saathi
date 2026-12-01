"""
The language of the plan being built or printed (1 Dec 2026): 'hi' (Hindi, every plan made before) or 'en' (an English-medium class's maths).

Plan generation sets it once (plan_service.generate_dainik_yojana, from the class's medium); printing a stored plan sets it from the plan's own
'medium' key (worksheet_service.render_worksheet). The code's own fixed lines ask it which language to write in, with t(hindi, english), so no
function has to pass a 'medium' argument along. Outside a plan it is 'hi': every caller that never sets it behaves exactly as before.

prefer_english_twins: an English-medium plan's last step. Wherever a field X_hi holds Hindi and its twin X_en holds the English (the
'Why this plan?' items, the worksheet instructions, the colour line, a re-teach mistake's name...), X_hi becomes that English: the app and
the printed sheet read the _hi fields.
"""
import contextlib
import contextvars
import re

_medium = contextvars.ContextVar("plan_medium", default="hi")
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def current() -> str:
    return _medium.get()


def is_english() -> bool:
    return _medium.get() == "en"


def t(hindi, english):
    """The Hindi, or in an English-medium plan the English."""
    return english if _medium.get() == "en" else hindi


@contextlib.contextmanager
def using(medium):
    """with using('en'): ... -- the plan built or printed inside is in that language ('hi' for anything but 'en')."""
    token = _medium.set("en" if medium == "en" else "hi")
    try:
        yield
    finally:
        _medium.reset(token)


def prefer_english_twins(obj, path: str = "") -> list:
    """In place: every X_hi with Devanagari whose X_en twin has text and no Devanagari takes the English. Returns the fields changed. Keys
    beginning with '_' are left alone."""
    changed = []
    if isinstance(obj, dict):
        for k in list(obj):
            if str(k).startswith("_"):
                continue
            v = obj[k]
            if isinstance(v, str) and k.endswith("_hi"):
                twin = obj.get(k[:-3] + "_en")
                if _DEVANAGARI.search(v) and isinstance(twin, str) and twin.strip() and not _DEVANAGARI.search(twin):
                    obj[k] = twin
                    changed.append(f"{path}.{k}".lstrip("."))
            elif isinstance(v, (dict, list)):
                changed += prefer_english_twins(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, (dict, list)):
                changed += prefer_english_twins(v, f"{path}[{i}]")
    return changed
