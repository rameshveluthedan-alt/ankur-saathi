"""
Maths answer keys computed by CODE (handover item 10, part 1). A worksheet problem that is a plain sum, difference or product, or a
missing-number one ('44 + ___ = 81', '___ + 29 = 74', '50 - ___ = 18'), has ONE right answer that arithmetic gives; the model's own `answer` is
replaced by it. Word problems, number-word problems and anything else are never touched. Used by the live plan (plan_service) and by the block
library's checks (library_pieces), so both work from the same rules. Plain Python: no database, no model.
"""
import re

_OPS = r"[+\-−–×x*]"
_TAIL = r"(?:\s*\([^)]*\))?\s*$"                                   # '27 + 15 = ___ (हासिल के साथ)': a short note after the sum is allowed
_BLANK = r"(?:_+|\?|□|\[\s*\])"
_PLAIN = re.compile(rf"^\s*(\d{{1,4}})\s*({_OPS})\s*(\d{{1,4}})\s*(?:=\s*{_BLANK}?\s*)?{_TAIL}", re.ASCII)
_MISSING_B = re.compile(rf"^\s*(\d{{1,4}})\s*({_OPS})\s*{_BLANK}\s*=\s*(\d{{1,4}}){_TAIL}", re.ASCII)        # a op ___ = c
_MISSING_A = re.compile(rf"^\s*{_BLANK}\s*({_OPS})\s*(\d{{1,4}})\s*=\s*(\d{{1,4}}){_TAIL}", re.ASCII)        # ___ op b = c


def _kind(op: str) -> str:
    return "add" if op == "+" else ("sub" if op in "-−–" else "mul")


def solve(problem_hi) -> "int | None":
    """The answer to a plain or missing-number problem, or None when the text is anything else (or has no whole, non-negative answer)."""
    text = str(problem_hi or "")
    m = _PLAIN.match(text)
    if m:
        a, k, b = int(m.group(1)), _kind(m.group(2)), int(m.group(3))
        val = a + b if k == "add" else (a - b if k == "sub" else a * b)
        return val if val >= 0 else None
    m = _MISSING_B.match(text)                                        # a op ? = c
    if m:
        a, k, c = int(m.group(1)), _kind(m.group(2)), int(m.group(3))
        if k == "add":
            val = c - a
        elif k == "sub":
            val = a - c
        else:
            if a == 0 or c % a:
                return None
            val = c // a
        return val if val >= 0 else None
    m = _MISSING_A.match(text)                                        # ? op b = c
    if m:
        k, b, c = _kind(m.group(1)), int(m.group(2)), int(m.group(3))
        if k == "add":
            val = c - b
        elif k == "sub":
            val = c + b
        else:
            if b == 0 or c % b:
                return None
            val = c // b
        return val if val >= 0 else None
    return None


def _same(given, val: int) -> bool:
    return re.sub(r"[\s,]", "", str(given if given is not None else "")) == str(val)


def compute_answer_keys(ws: dict) -> list:
    """Write the computed answer over the model's, in place, for every problem `solve` can do. Returns one line per answer changed."""
    log = []
    for p in (ws or {}).get("problems") or []:
        if not isinstance(p, dict):
            continue
        val = solve(p.get("problem_hi"))
        if val is None:
            continue
        if not _same(p.get("answer"), val):
            log.append(f"problem {p.get('number')}: answer {p.get('answer')!r} -> {val} (computed)")
            p["answer"] = str(val)
    return log


def fix_plan_answer_keys(plan: dict) -> list:
    """compute_answer_keys for each group's worksheet, in place. Returns what was changed as records, for the plan to keep (handover item 10):
    [{group, problem, problem_hi, model_answer, computed_answer}], empty when every key was already right."""
    fixes = []
    for g, ws in ((plan or {}).get("worksheets") or {}).items():
        if not isinstance(ws, dict):
            continue
        before = {id(p): p.get("answer") for p in ws.get("problems") or [] if isinstance(p, dict)}
        compute_answer_keys(ws)
        for p in ws.get("problems") or []:
            if isinstance(p, dict) and id(p) in before and before[id(p)] != p.get("answer"):
                fixes.append({"group": g, "problem": p.get("number"), "problem_hi": p.get("problem_hi"),
                              "model_answer": before[id(p)], "computed_answer": p.get("answer")})
    return fixes


def compute_plan_answer_keys(plan: dict) -> list:
    """The same, as one log line per change (the group first)."""
    return [f"{f['group']} problem {f['problem']}: answer {f['model_answer']!r} -> {f['computed_answer']} (computed)" for f in fix_plan_answer_keys(plan)]
