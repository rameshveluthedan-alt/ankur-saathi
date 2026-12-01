"""
A worksheet's instruction must fit its questions (1 Dec 2026, from the review of the pilot's plans: the N1.2.4 Progressor sheet said "write each number in
the tens-ones box", but only questions 1 and 2 had the box; the N2.2.2 sheet said "break each number into hundreds, tens and ones", and two of its
questions asked something else). A child reads the instruction first, and a teacher copies it to the board.

Two cases are found, and the instruction is completed with ONE fixed sentence that names the questions (the instruction itself is never rewritten):
  1. it names a place-value box (दहाई / इकाई / सैकड़ा / हासिल + बॉक्स / खाना / चार्ट / ग्रिड), and some questions have no box
     (the printed sheet draws a box only for a question with show_pv_grid):
       some have one -> "बॉक्स केवल प्रश्न 1 और 2 में है। बाकी प्रश्नों के उत्तर खाली जगह पर लिखें।"
       none has one  -> "इस शीट पर बॉक्स नहीं छपा है। ज़रूरत हो तो कॉपी में बॉक्स खुद बनाएँ।"
  2. it says to break EACH number into hundreds / tens / ones, and some questions do not ask that:
       -> "प्रश्न 2 में वही करें जो प्रश्न में लिखा है।"     (a question about a digit's value, or with a place-value box, is about the places too)
An instruction that already names its questions ("पहले दो सवालों में", "प्रश्न 1-2 में", "जहाँ बॉक्स है") is left alone. Adding the sentence twice
is impossible (a stored plan can pass through again). The Hindi of the three sentences is for the education lead to approve.
Plain Python: no database, no model.
"""
import re

from app.services import plan_language

_RR = "(?:ड़|ड़)"           # ड़ written as one letter or as ड + nukta: both are in the library
PV = re.compile(rf"दहाई|इकाई|सैक{_RR}|हासिल|\btens\b|\bones\b|\bhundreds\b|\bcarry", re.I)
BOX = re.compile(r"बॉक्स|खान[ाेों]|ग्रिड|चार्ट|तालिका|\bbox(es)?\b|\bgrid\b|\bchart\b|\btable\b", re.I)
BREAK = re.compile(rf"तो{_RR}|विस्तार|\bbreak|\bexpand", re.I)
EACH = re.compile(r"हर |सभी |प्रत्येक|\beach\b|\bevery\b|\ball\b", re.I)
SCOPED = re.compile(r"(प्रश्न|प्रश्नों|सवाल|सवालों)\s*\d|पहले\s+(दो|तीन|चार|पाँच)|जहाँ\s+(बॉक्स|खाना)|जिन\s+(सवालों|प्रश्नों)|बॉक्स\s+वाले"
                    r"|\bquestions?\s+\d|\bfirst\s+(two|three|four|five)\b|\bwhere\s+(there\s+is\s+)?(a|the)\s+box", re.I)
# a question about the places: a sum of places (300 + 50 + 2), the places by name, a digit's value ("58 में 5 का मान"), or a printed place-value box
_EXPANSION_Q = re.compile(rf"\+|दहाई|इकाई|सैक{_RR}|विस्तार|तो{_RR}|का\s+(स्थानीय\s+)?मान")

BOX_SOME_HI, BOX_SOME_EN = "बॉक्स केवल प्रश्न {n} में है। बाकी प्रश्नों के उत्तर खाली जगह पर लिखें।", "Only question{s} {n} {have} the box. Write the other answers in the blank."
BOX_NONE_HI, BOX_NONE_EN = "इस शीट पर बॉक्स नहीं छपा है। ज़रूरत हो तो कॉपी में बॉक्स खुद बनाएँ।", "The sheet has no printed box. Draw the box in your notebook if you need it."
ASKS_HI, ASKS_EN = "प्रश्न {n} में वही करें जो प्रश्न में लिखा है।", "In question{s} {n}, do what the question asks."
_ADDED = ("बॉक्स केवल प्रश्न", "इस शीट पर बॉक्स नहीं छपा", "में वही करें जो प्रश्न में लिखा है", "have the box. Write the other", "has the box. Write the other",
          "The sheet has no printed box", "do what the question asks")


def _nums(ns, joiner):
    ns = [str(n) for n in ns]
    return ns[0] if len(ns) == 1 else ", ".join(ns[:-1]) + f" {joiner} " + ns[-1]


def _sentences(text):
    return [s for s in re.split(r"(?<=[।.!?])\s+|\n+", str(text or "")) if s.strip()]


def _says(text, *needs):
    """Some ONE sentence of the instruction has every pattern in needs."""
    return any(all(p.search(s) for p in needs) for s in _sentences(text))


def _questions(ws):
    """The numbered questions a child answers (not a drawn item that lays itself out)."""
    out = []
    for i, p in enumerate(ws.get("problems") or []):
        if isinstance(p, dict) and not p.get("item_type"):
            out.append((p.get("number") or i + 1, p))
    return out


def check_sheet(ws: dict) -> list:
    """[(kind, [question numbers])] of the ways this sheet's instruction does not fit its questions. Kind: 'box_some', 'box_none', 'asks'."""
    if not isinstance(ws, dict):
        return []
    ins = f"{ws.get('instructions_hi') or ''}\n{ws.get('instructions_en') or ''}"
    qs = _questions(ws)
    if not qs or SCOPED.search(ins) or any(a in ins for a in _ADDED):
        return []
    out = []
    if _says(ins, PV, BOX):
        boxed = [n for n, p in qs if p.get("show_pv_grid")]
        if not boxed:
            out.append(("box_none", []))
        elif len(boxed) < len(qs):
            out.append(("box_some", boxed))
    if _says(ins, PV, BREAK, EACH):
        other = [n for n, p in qs if not p.get("show_pv_grid") and not _EXPANSION_Q.search(str(p.get("problem_hi") or ""))]
        if other and len(other) < len(qs):
            out.append(("asks", other))
    return out


def fit_sheet(ws: dict) -> list:
    """Complete, in place, the instruction of one sheet. Returns one line per sentence added."""
    log = []
    for kind, ns in check_sheet(ws):
        if kind == "box_some":
            hi = BOX_SOME_HI.format(n=_nums(ns, "और"))
            en = BOX_SOME_EN.format(n=_nums(ns, "and"), s="s" if len(ns) > 1 else "", have="have" if len(ns) > 1 else "has")
        elif kind == "box_none":
            hi, en = BOX_NONE_HI, BOX_NONE_EN
        else:
            hi = ASKS_HI.format(n=_nums(ns, "और"))
            en = ASKS_EN.format(n=_nums(ns, "and"), s="s" if len(ns) > 1 else "")
        hi = plan_language.t(hi, en)                 # an English-medium plan's sheet: English in both (1 Dec)
        for key, add in (("instructions_hi", hi), ("instructions_en", en)):
            old = str(ws.get(key) or "").rstrip()
            joiner = plan_language.t("। ", ". ") if key == "instructions_hi" else ". "          # the Hindi full stop, or on an English-medium sheet the English one (1 Dec)
            ws[key] = (old + (" " if old and old[-1] in "।.!?" else (joiner if old else "")) + add).strip()
        log.append(f"{kind}: «{hi}»")
    return log


def check_worksheet_fit(plan: dict) -> list:
    """Every sheet of a plan. Returns one line per sentence added, naming the group."""
    log = []
    for g, ws in ((plan or {}).get("worksheets") or {}).items():
        log += [f"{g}: {line}" for line in fit_sheet(ws)]
    return log
