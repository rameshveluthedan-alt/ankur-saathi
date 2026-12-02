# Release checklist: lab/english → main (English medium, for the Chennai pilot from Fri 4 Dec 2026)

Same shape as `docs/RELEASE_1DEC.md`. `lab/english` is built **on top of `lab/prompt-v2`**: if the 1 Dec release is not merged yet,
**this one merge carries both**. Do the 1 Dec lab checks too (`docs/RELEASE_1DEC.md`, "Before the merge"), then follow this file only.

- **Database:** one new column, `teachers.class_medium` ('hi' default), **added by the app itself on first use** (`db/schema/14_class_medium.sql`).
  Nothing to run by hand. Every existing teacher stays Hindi medium.
- **No settings change, no new requirement, no Dockerfile change.** The image changes in `backend/`, `prompts/`, `pwa/`, `scripts/` and
  `db/seeds/` (the new English library `db/seeds/library_en/`, 455 pieces, and 3 corrected Hindi pieces).

## What is in it

| For whom | Change |
| --- | --- |
| **Every teacher (Hindi too)** | **The हिं / EN pill is gone from inside the app.** It stays only on the sign-in screens. The app language (buttons and menus) is now on **Profile → App language**. Tell the pilot teachers (section 8). |
| School leader | **Class medium** on Profile, in her list of teachers (her own class too): Hindi medium or English medium. The teacher sees it and cannot change it. |
| English-medium teachers (maths only) | AI plans asked for and written in English; the code's own lines and checks in English; the printed maths sheets in English; photos marked with an English prompt; quick and offline plans from the English library. **Hindi literacy stays Hindi** for every class. |
| Hindi-medium teachers | Nothing changes in their plans (checked identical: quick plans, AI prompts, printed sheets, photo prompts). Quick plans for N2.3.2 and N3.3.1 change because 3 Hindi library errors were corrected (the carry box above the tens; the missing 83 in an answer row; adding ones first, then tens, then hundreds). |
| Everyone with offline plans | The Hindi library version changes, so **phones prepare their offline plans again** (once). |

**For the education lead:** the 3 Hindi library corrections (`MANIFEST.json` notes "For the education lead's review") and the new
Hindi on Profile (`docs/HANDOVER.md` item 31: 'कक्षा का माध्यम', 'हिंदी माध्यम', 'अंग्रेज़ी माध्यम', …) go live before her answer.

**Not in it (later):** two sections of one teacher in different mediums; Hindi teacher's lines with English board work.

## Thursday: the lab with real AI (your key, before the merge)

The run uses **your key** in the lab `backend/.env` and costs real credits. Nothing is spent without your yes.

1. **English AI plans for all 53 maths skills** (about **$5–7**, about an hour; `--max-cost 8` stops it before $8):
   ```powershell
   cd C:\dev\Ankur-Saathi-lab
   python scripts\batch_generate.py --medium en --max-cost 8
   ```
   The test teacher's class is set to English for the run and put back afterwards. **Expect:** every skill `ok`, worksheets render,
   **no `hindi_left_in_english` warning**. Report: `docs\batch\batch_results_en.csv`; the plans: `docs\batch\plans_en\`.
   A free dry run first, if you like: add `--stub --yes --limit 3`.
2. **Read 3 or 4 of the English plans** (one per grade) the way a Chennai teacher would. Claude can turn them into readable pages.
3. **Photo marking in English (about $0.05 a photo):** print 2 or 3 English sheets of one plan (step 1's N2.3.2 is good), fill them in by
   hand as children would (some right, a forgotten carry, an answer in words, a blank), photograph them, and write the truth file
   (`docs/VISION_PHOTO_TEST.md`). Then:
   ```powershell
   python scripts\eval_vision.py --plan docs\batch\plans_en\N2.3.2.json --competency N2.3.2 --level progressor --photos <folder> --truth <file.csv>
   ```
   It says "English-medium plan: the photos are marked with the English prompt." **Expect:** the answers read right, roll numbers found.

## Before the merge: on the lab (no AI credit)

Backend on port 8001 with the dummy key, the app from `pwa` (`npm run dev`), as for the earlier lab checks.

1. **Leader sets the medium:** sign in as a leader, Profile → her teachers → set one teacher to **English medium**. Sign in as that
   teacher: Profile shows the medium and she cannot change it; the app starts in English; **no हिं / EN pill** on the screens after sign-in.
2. **Quick plan (⚡) N2.3.2 at 45, 60 and 90** for that teacher: all English, the plan screen's chip says English medium,
   "How this plan was made" says translated pieces. **Print** the Progressor sheet: English labels only (H / T / O, "Answer").
3. **A Hindi literacy plan** for the same teacher: Hindi, as before.
4. **Offline:** the Plan screen prepares its offline plans; then airplane mode, a quick maths plan: English.
5. **A Hindi teacher** of the same school: quick plan N2.3.2: Hindi as before (with the carry box above the tens).
6. Set the teacher back to Hindi medium if it is a pilot account.

## 1–2. Merge and gate

Note the revision serving now **before** anything changes: it is the rollback target.

```powershell
gcloud run services describe $SERVICE --region $REGION --format="value(status.traffic[0].revisionName)"
```

```powershell
cd C:\dev\Ankur-Saathi
git branch --show-current; git status --short; git fetch origin
git merge --no-edit lab/english; git log --oneline -3
```

In a **separate window**, with the dummy key:

```powershell
cd C:\dev\Ankur-Saathi
$env:ANTHROPIC_API_KEY = "sk-dummy-never-used"
python scripts\run_tests.py --env-file backend\.env --pwa
cd pwa; npm run build; cd ..
```

- **Expected to fail:** `test_submission_check` only. `test_demo_seed` may fail on the date.
- `test_auth_flow`: if it fails, run it again alone; if it fails twice, stop.
- Anything else: stop.

## 3. Settings file (unchanged, but it still REPLACES every live setting)

As in `docs/RELEASE_1DEC.md` section 3: generate it in the window you deploy from and check `DB_HOST` and the caps.

## 4. Deploy, 5. Jobs

Exactly as `docs/RELEASE_1DEC.md` sections 4 and 5 (the deploy command, `/health` 200, then the two jobs on the new image and one usage run).

## 6. The Chennai accounts (live database)

Run `auth_admin.py` **from your own machine through the Cloud SQL Auth Proxy** (a Cloud Run job would print the temporary passwords into
Cloud Logging; `docs/RELEASE_PROMPT_V2.md`, "Pilot accounts").

- **New school:** `python scripts\auth_admin.py create-school --school <CODE> --leader <LEADER> --teachers <T1,T2> --grades 1,2,3 --medium en [--printer yes|no] [--block ...] [--district ...]`
- **Accounts that already exist:** `python scripts\auth_admin.py set-medium --code <TEACHER> --medium en`, or the leader does it on Profile.

## 7. Smoke test on live

Your own test account, never a pilot teacher's.
- Set it to **English medium** (Profile as its leader, or `set-medium`). **Quick plan N2.3.2 at 60:** English, printed sheet English.
- **One AI plan** in English (one Generate, about 13 cents): English, no Hindi.
- A **Hindi literacy** quick plan: Hindi.
- **App update:** the phone shows "🔄 ऐप का नया संस्करण तैयार है"; tap Refresh; **no pill** inside the app; App language on Profile.
- **Offline:** the Plan screen prepares offline plans again.
- Set the test account back to Hindi medium.

## 8. If something is wrong

Roll back by traffic to the revision noted in step 1–2:

```powershell
gcloud run services update-traffic $SERVICE --region=$REGION --to-revisions=REVISION-NAME=100
```

Safe: the old code ignores `class_medium` (the column stays; nobody needs to remove it) and reads a stored English plan like any other.
But **an English-medium teacher then gets Hindi plans again**: tell the Chennai school before Friday's lesson.

## 9. After it is live

- `git push origin main`.
- First hour: the logs for `httpRequest.status>=500`.
- **Tell all pilot teachers:** close and reopen the app (or tap Refresh); the language button is now on **Profile → App language**.
- **Tell the Chennai leader:** the class medium is on Profile, in her list of teachers; maths plans follow it, Hindi reading stays Hindi.
- **Tell Vaishnavi:** the 3 library corrections and the new Profile Hindi are live.
- Next morning: `.\scripts\pilot_report.ps1`: an English plan with Hindi left in it appears under To follow up (`hindi_left_in_english`).
