#!/usr/bin/env python3
"""
Content-rule fixes of 12 Dec 2026 in the knowledge libraries (misconceptions, remedial activities, TLMs, reading passages):
no coloured chalk or colour-coding (white chalk only), respectful Hindi for elders, one factual error, natural Hindi, and the
passages' true word counts. Each fix is an exact phrase swap inside one column of one row, so running it twice changes nothing.

The seed files (db/seeds/...) already carry the new text, so a fresh database needs nothing. For an EXISTING database (the live one):

    python scripts/content_fixes_12dec.py --env-file backend/.env            shows what would change (nothing is written)
    python scripts/content_fixes_12dec.py --env-file backend/.env --write    writes it
    (the live database: .\\scripts\\pilot_report.ps1 -Script content_fixes_12dec.py -ScriptArgs @('--write'))

    python scripts/content_fixes_12dec.py --seeds                            (once, already done) the same swaps in the seed files

After the live run, rebuild the search index for the changed rows (scripts/embed_content.py, no AI credits).
"""
import argparse
import asyncio
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
TLM, INT, PAS = "db/seeds/content/01_anchors_tlm.sql", "db/seeds/content/02_interventions.sql", "db/seeds/content/03_passages.sql"
MIS_L, MIS_N = "db/seeds/literacy/03_misconceptions.sql", "db/seeds/numeracy/03_misconceptions.sql"

# (seed file, table, row id, column, old phrase, new phrase)
FIXES = [
    # white chalk only: no red circles, no colour-coding, no colouring by children
    (TLM, "tlm_references", "TLM-006", "diy_instructions",
     "Children can cut and colour.", "Cut them out before class and write each value large, so it is easy to read."),
    (INT, "intervention_templates", "INT-LIT-001", "steps",
     "Circle the distinguishing stroke in red.", "Draw a box around the distinguishing stroke and underline it twice."),
    (INT, "intervention_templates", "INT-LIT-001", "steps",
     "अलग करने वाली रेखा लाल से घेरें।", "अलग करने वाली रेखा के चारों ओर डिब्बा बनाएँ और उसके नीचे दो लकीरें खींचें।"),
    (INT, "intervention_templates", "INT-LIT-006", "steps",
     "Write 3 examples highlighting ि position in red.", "Write 3 more examples and draw an arrow to the ि in each."),
    (INT, "intervention_templates", "INT-LIT-006", "steps",
     "3 उदाहरण लाल से ि स्थान दर्शाएँ।", "3 और उदाहरण लिखें और हर एक में ि की ओर तीर बनाएँ।"),
    (MIS_L, "misconceptions", "L0.3.1-M1", "intervention_strategy",
     "Use colour to mark the difference.", "Mark the difference by drawing a box around that stroke and underlining it twice."),
    (MIS_L, "misconceptions", "L1.3.3-M1", "intervention_strategy",
     "Highlight with colour in worksheets.", "On the board and on worksheets, draw a box around the line or lines."),
    (MIS_L, "misconceptions", "L1.3.3-M2", "intervention_strategy",
     "Colour-code the distinguishing element.", "Draw a box around the extra tick."),
    (MIS_L, "misconceptions", "L1.7.2-M1", "intervention_strategy",
     "Practice with highlighting left-placement in red.", "Practice by drawing an arrow to the ि on the left of the letter."),
    (MIS_N, "misconceptions", "N2.3.1-M1", "intervention_strategy",
     "Colour-code columns.", "Write T and O large at the top and draw a thick line between the columns."),
    (MIS_N, "misconceptions", "N2.3.2-M3", "intervention_strategy",
     "Colour-code: \"In 12,", "Point and say: \"In 12,"),
    (MIS_N, "misconceptions", "N2.3.4-M3", "intervention_strategy",
     "Use colour-coding: green = no borrow, red = borrow.", "Mark each problem before solving it: a tick (✓) for no borrow, a circle (○) for borrow."),
    # passages: natural Hindi, respectful Hindi for an elder, a factual error
    (PAS, "reading_passages", "RP-003", "passage_hi", "मेरा स्कूल घर से पास है।", "मेरा स्कूल घर के पास है।"),
    (PAS, "reading_passages", "RP-003", "comprehension_questions", "\"घर से पास\"", "\"घर के पास\""),
    (PAS, "reading_passages", "RP-004", "passage_hi",
     "रामू एक किसान है। वह रोज़ सुबह खेत में जाता है।", "रामू काका किसान हैं। वे रोज़ सुबह खेत में जाते हैं।"),
    (PAS, "reading_passages", "RP-004", "passage_hi", "रामू की फ़सल सूखने लगी। रामू बहुत चिंतित था।", "रामू काका की फ़सल सूखने लगी। वे बहुत चिंतित थे।"),
    (PAS, "reading_passages", "RP-004", "passage_hi", "रामू ने ख़ुशी से नाचना शुरू किया। अब उसकी फ़सल", "रामू काका ख़ुशी से नाचने लगे। अब उनकी फ़सल"),
    (PAS, "reading_passages", "RP-004", "comprehension_questions", "रामू क्या काम करता है?", "रामू काका क्या काम करते हैं?"),
    (PAS, "reading_passages", "RP-004", "comprehension_questions", "रामू ने नाचना क्यों शुरू किया?", "रामू काका नाचने क्यों लगे?"),
    (PAS, "reading_passages", "RP-008", "passage_hi",
     "सैनिक मधुमक्खियाँ छत्ते की रक्षा करती हैं।", "कुछ श्रमिक मधुमक्खियाँ पहरा देकर छत्ते की रक्षा करती हैं।"),
]
JSONB = {"steps", "comprehension_questions"}
NOTE = re.compile(r"\('(RP-\d+)', '[^']*',\s*'([^']*)',\s*(\d+),")


def words(text):
    """The words a child reads: tokens with at least one letter (a dash on its own is not a word)."""
    return sum(1 for t in text.split() if any(ch.isalpha() or "ऀ" <= ch <= "ॿ" for ch in t))


def fix_seeds():
    texts = {}
    for f, _t, rid, col, old, new in FIXES:
        s = texts.setdefault(f, (ROOT / f).read_text(encoding="utf-8"))
        if new in s and old not in s:
            continue                                    # already done
        start = s.index(f"('{rid}',")
        end = s.find("\n('", start + 1)
        end = len(s) if end < 0 else end
        block = s[start:end]
        assert block.count(old) == 1, (rid, col, old)
        texts[f] = s[:start] + block.replace(old, new) + s[end:]
    s = texts.setdefault(PAS, (ROOT / PAS).read_text(encoding="utf-8"))
    texts[PAS] = NOTE.sub(lambda m: m.group(0)[: m.start(3) - m.start(0)] + str(words(m.group(2))) + ",", s)
    for f, s in texts.items():
        with open(ROOT / f, "w", encoding="utf-8", newline="") as fh:
            fh.write(s)
        print("seed file:", f)


async def fix_db(args):
    import anchor_common as ac
    db = await ac.connect(args)
    try:
        done = todo = 0
        for _f, table, rid, col, old, new in FIXES:
            val = await db.fetchval(f"SELECT {col}::text FROM {table} WHERE id = $1", rid)
            if val is None:
                print(f"  MISSING row {table} {rid}")
                continue
            if old not in val:
                print(f"  ok      {rid} {col}: {'already fixed' if new in val else 'phrase not found (changed by hand?)'}")
                continue
            todo += 1
            print(f"  change  {rid} {col}: {old!r} -> {new!r}")
            if args.write:
                cast = "::jsonb" if col in JSONB else ""
                await db.execute(f"UPDATE {table} SET {col} = replace({col}::text, $2, $3){cast} WHERE id = $1", rid, old, new)
                done += 1
        for r in await db.fetch("SELECT id, passage_hi, word_count FROM reading_passages ORDER BY id"):
            n = words(r["passage_hi"])
            if args.write:
                n = words(await db.fetchval("SELECT passage_hi FROM reading_passages WHERE id = $1", r["id"]))
            if n != r["word_count"]:
                todo += 1
                print(f"  change  {r['id']} word_count: {r['word_count']} -> {n}")
                if args.write:
                    await db.execute("UPDATE reading_passages SET word_count = $2 WHERE id = $1", r["id"], n)
                    done += 1
        print(f"{todo} change(s) found; {done} written" + ("" if args.write else " (add --write to write them)"))
    finally:
        await db.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", action="store_true", help="apply the swaps to the seed files instead of a database")
    ap.add_argument("--write", action="store_true", help="write the changes to the database (otherwise only show them)")
    import anchor_common as ac
    ac.add_db_args(ap)
    args = ap.parse_args()
    if args.seeds:
        fix_seeds()
    else:
        asyncio.run(fix_db(args))


if __name__ == "__main__":
    main()
