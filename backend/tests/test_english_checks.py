"""
English medium, step 2c (1 Dec 2026): the code's checks read English words in an English-medium plan. The show-me (CFU) checks: the verdict
('Wrong', 'Not right'), the words that ask for arithmetic, comparisons ('Which is bigger?'), number names ('forty-seven'), a question told as a
story ('A child wrote ...'), vague listen-for entries, a 'wrong line' answer; the worksheet label check reads '4 tens, 6 ones' and English
number names; the flash-card prep line is built from an English lesson, in English. And the same English words change NOTHING in a Hindi plan.
No database, no model.

    python backend/tests/test_english_checks.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.services import cfu, diagnostic_fit, english_numbers, hindi_numbers, plan_language

failures = []


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def problems(item, **kw):
    args = dict(valid_ids={"N2.3.2-M1"}, avoid=set(), rules={}, strict=True, compare=True)
    args.update(kw)
    return cfu.check_item(item, **args)


def q(kind, question, expected, shows="it checks the key idea"):
    return {"kind": kind, "question_hi": question, "expected_hi": expected, "listen_for": [], "shows_hi": shows}


# ── English number names ──
check("names: forty-seven", english_numbers.has_name("forty-seven", 47) and english_numbers.has_name("Forty seven", 47))
check("names: fourteen is not four", not english_numbers.has_name("fourteen", 4))
check("names: one hundred and five", english_numbers.has_name("one hundred and five", 105) and english_numbers.has_name("one hundred five", 105))
check("values: a sentence", english_numbers.values("Write forty-seven in digits") == {47}, english_numbers.values("Write forty-seven in digits"))
check("values: three hundred and five", english_numbers.values("three hundred and five") == {305}, english_numbers.values("three hundred and five"))
check("values: two numbers", english_numbers.values("Which is bigger, twelve or seven?") == {12, 7})

with plan_language.using("en"):
    # the verdict of a 'right or wrong?' line
    check("verdict: Wrong", cfu._verdict("Wrong. 80") == (False, True))
    check("verdict: Not right", cfu._verdict("Not right, 80") == (False, True))
    check("verdict: Right", cfu._verdict("Right") == (True, False))
    check("verdict: Incorrect is not correct", cfu._verdict("Incorrect") == (False, True))
    check("verdict: 'the correct answer' is not a verdict", cfu._verdict("Wrong; the correct answer is 62") == (False, True))

    # spot_error: the line 34 + 28 = 52 is wrong
    line = "Look at the board: 34 + 28 = 52. Is it right or wrong?"
    check("spot_error: 'Wrong, 62' passes", problems(q("spot_error", line, "Wrong, 62")) == [], problems(q("spot_error", line, "Wrong, 62")))
    check("spot_error: 'Right' is caught", any("says it is right" in p for p in problems(q("spot_error", line, "Right"))))
    ok_line = "Look at the board: 34 + 28 = 62. Is it right or wrong?"
    check("spot_error: a right line answered 'Wrong' is caught", any("answer says it is wrong" in p for p in problems(q("spot_error", ok_line, "Wrong"))))
    check("spot_error: a right line answered 'Right' passes", problems(q("spot_error", ok_line, "Right")) == [])
    check("spot_error: asks for the correct answer, gives none", any("real result" in p for p in problems(q("spot_error", "Look at the board: 34 + 28 = 52. Wrong? Write the correct answer.", "Wrong"))))

    # a full stop after a number ends the sentence; a decimal stays a decimal
    check("stops: '= 52.' is read", cfu.STATED_RE.findall(cfu._prep("Look: 34 + 28 = 52.")) == [("34", "+", "28", "52")])
    check("stops: 2.5 is not split", cfu._stops("2.5 kg") == "2.5 kg")

    # arithmetic written in words
    word = "Ravi has 50 rupees. He spends 20 rupees. How many rupees are left?"
    check("words: 'left' asks for arithmetic, 30 passes", problems(q("compute", word, "30")) == [])
    check("words: an impossible answer is caught", any("not a sum, difference or product" in p for p in problems(q("compute", word, "45"))))

    # comparisons
    check("compare: bigger of 47 and 74 = 74 passes", problems(q("choose", "Which is bigger, 47 or 74?", "74")) == [])
    check("compare: bigger answered 47 is caught", any("should be 74" in p for p in problems(q("choose", "Which is bigger, 47 or 74?", "47"))))
    check("compare: smaller answered in words passes", problems(q("choose", "Which is smaller, 47 or 74?", "forty-seven")) == [])
    check("compare: three-way, equal amounts need 'equal'", any("equal" in p for p in problems(q("answer", "8 mangoes and 8 mangoes: more, fewer or equal?", "More"))))
    check("compare: three-way 'the same' passes", problems(q("answer", "8 mangoes and 8 mangoes: more, fewer or equal?", "The same")) == [])

    # compute with the answer in words
    check("compute: 'sixty-two' gives 34 + 28", problems(q("compute", "Work out 34 + 28.", "sixty-two")) == [])

    # a story about a child
    story = q("spot_error", "A child wrote 34 + 28 = 52. Is it right?", "Wrong, 62")
    check("story: 'A child wrote' is caught", any("story about a child" in p for p in problems(story)))
    check("story: 'Look at the board' is fine", not any("story" in p for p in problems(q("spot_error", line, "Wrong, 62"))))

    # vague listen-for and the 'wrong line' guess
    vague = {"kind": "compute", "question_hi": "Work out 34 + 28.", "expected_hi": "62", "shows_hi": "",
             "listen_for": [{"misconception_id": "N2.3.2-M1", "wrong_answer_hi": "a random answer like 99"}]}
    check("vague: 'a random answer like 99' removed", cfu._without_vague_listen(vague, True)[1] == 1)
    check("wrong line: 'Wrong, 62'", cfu._is_wrong_line(q("spot_error", line, "Wrong, 62")))
    check("wrong line: 'No, it is 62'", cfu._is_wrong_line(q("spot_error", line, "No, it is 62")))
    check("wrong line: 'Right' is not", not cfu._is_wrong_line(q("spot_error", ok_line, "Right")))

    # the worksheet label check
    check("labels: '4 tens, 6 ones' is 46", 46 in diagnostic_fit.numbers_of({"problem_hi": "Write the number.", "answer": "4 tens, 6 ones"}))
    check("labels: 'Write fourteen in digits' has 14", 14 in diagnostic_fit.numbers_of({"problem_hi": "Write fourteen in digits.", "answer": ""}))
    check("labels: a teen number keeps its label", diagnostic_fit.fits({"problem_hi": "Write fourteen in digits.", "answer": ""}, "N1.2.3-M2") is True)

    # the flash-card prep line
    plan = {"rotation_schedule": {"blocks": [
        {"type": "teach", "teach_group": "beginner", "talking_points": {"i_do_hi": "Show the card 23. It has 2 tens and 3 ones. Then 47.", "we_do_hi": "Hold up the cards 58 and 61."}},
        {"type": "teach", "teach_group": "progressor", "talking_points": {"i_do_hi": "Show a card showing 305."}}]},
        "prep_hi": ["Flash cards (TLM-007): numbers 10 to 99", "Chalk"]}
    log = hindi_numbers.repair_flash_cards(plan)
    line0 = plan["prep_hi"][0]
    check("cards: read from the English lesson", "23, 47, 58, 61" in line0 and "305" in line0, line0)
    check("cards: the line is English, keeps the TLM code", line0.startswith("Make flash cards (TLM-007)") and "6 cards in all" not in line0 and "5 cards in all" in line0, line0)
    check("cards: no Hindi in the line", not plan_language._DEVANAGARI.search(line0))
    check("cards: by group, the explanation's 2 and 3 are not cards", "for the Beginners: 23, 47, 58, 61; for the Progressors: 305." in line0, line0)
    one = {"rotation_schedule": {"blocks": [{"type": "teach", "teach_group": "beginner", "talking_points": {"i_do_hi": "Hold up the card 5 and ask its name."}}]}, "prep_hi": []}
    hindi_numbers.repair_flash_cards(one)
    check("cards: one card is '1 card in all' (2 Dec review: '5. 1 cards in all')", one["prep_hi"] and one["prep_hi"][0].endswith("for the Beginners: 5. 1 card in all."), one["prep_hi"])
    check("cards: repair_place_value runs for English (repeats + cards)", isinstance(hindi_numbers.repair_place_value(plan), list))

    # an observed task's materials named in the You Do (2 Dec: 'Pebbles' was not found in 'give each pair 20 pebbles': 8 false warnings in the English library)
    from app.services import writing_sheets as wsx
    words = wsx._material_words_en(["Pebbles", "Seeds", "Bottle caps", "Sticks (for each child)"])
    check("materials: English key words in small letters, everyday words left out", words == {"pebbles", "seeds", "bottle", "caps", "sticks", "child"}, words)

# ── a Hindi plan: the English words change nothing ──
check("hindi: a full stop after a number is left as it was", cfu._prep("34 + 28 = 52.") == "34 + 28 = 52.")
check("hindi: 'Wrong' is not a verdict", cfu._verdict("Wrong") == (False, False))
check("hindi: 'गलत, 62' still is", cfu._verdict("गलत, 62") == (False, True))
check("hindi: 'forty-seven' is not 47", not cfu.has_number("forty-seven", 47))
check("hindi: 'Which is bigger' is not a comparison", not cfu._is_comparison("Which is bigger, 47 or 74?"))
check("hindi: 'A child wrote' is not flagged", not cfu._style_problems("A child wrote 34 + 28 = 52. Is it right?"))
check("hindi: '4 tens, 6 ones' is not read", 46 not in diagnostic_fit.numbers_of({"problem_hi": "x", "answer": "4 tens, 6 ones"}))
hplan = {"rotation_schedule": {"blocks": [{"type": "teach", "teach_group": "beginner", "talking_points": {"i_do_hi": "कार्ड 23 दिखाएँ। फिर 47"}}]}, "prep_hi": []}
hindi_numbers.repair_flash_cards(hplan)
check("hindi: the card line is still Hindi", hplan["prep_hi"] and hplan["prep_hi"][0].startswith("फ्लैश कार्ड बनाएँ") and "23, 47" in hplan["prep_hi"][0], hplan["prep_hi"])

if failures:
    print(f"\nFAILED: {len(failures)}")
    sys.exit(1)
print("\nALL OK")
