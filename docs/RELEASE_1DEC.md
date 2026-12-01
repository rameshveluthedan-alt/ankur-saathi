# Release checklist: lab/prompt-v2 → main (1 Dec 2026)

Same steps as `docs/RELEASE_30NOV.md`, **without the settings change**. This release is **7 commits on top of `main` (`a051e92`)**, this note included.
No database schema change, no new requirement, no Dockerfile change, no change in `deploy/` or `pwa/`. The image changes in `backend/`, `prompts/` and `db/seeds/library/` (4 corrected pieces and the MANIFEST).

**Why now:** two things a teacher or a child sees today are wrong: the perimeter cards 6 and 8 of N3.5.2 give an answer that does not match the card, and PLT002's N1.2.4 Progressor sheet says "write each number in the box" when only questions 1 and 2 have one.

## What is in it

| For whom | Change |
| --- | --- |
| Teachers (every plan, and plans already stored when printed) | **Instruction fit:** a sheet that names a place-value box when only some questions have one, or says to break each number into places when some questions ask something else, gets one fixed sentence naming the questions ("बॉक्स केवल प्रश्न 1 और 2 में है। बाकी प्रश्नों के उत्तर खाली जगह पर लिखें।"). 47 of the 513 stored library sheets. |
| Teachers (every plan, and plans already stored when printed) | **Dots in fives:** a row of 6 or more of the same dot or counted symbol is split into groups of five ("• • • • •  • • •"); the compare boxes too. |
| Teachers (quick plans) | **Library corrections:** 5 places in 4 pieces where the AI had left both versions of a sentence: the L1.7.2 dictation list, perimeter cards 6 and 8 of N3.5.2 (wrong answers), the L3.7.2 options (story not in the bank), an L0.2.3 line. The library version changes: **phones prepare their offline plans again**. |
| Operator | **Plan checks in the pilot report:** each new plan keeps what the checks found (`plan_content._checks`); `pilot_daily.py` section 2 shows the repairs and the warnings left, and To follow up names a plan with a warning a teacher would trip over. The self-correction check was tuned (plain यानी no longer flagged). An observed, writing or reading-aloud sheet no longer gets "answer missing". |
| Nobody (docs) | `docs/RELEASE_30NOV.md` corrected: the jobs carry only `DB_PASSWORD`. |

**Hindi for the education lead:** the three new sentences of the instruction fit (`backend/app/services/worksheet_fit.py`) and the 5 library corrections (`C:\dev\plan_review\self_corrections_review.xlsx`) go live before her answer; her wording replaces them in a later release if she prefers another.

## Before the merge: on the lab (no AI credit)

1. Make a **quick plan** (⚡) for **N1.2.4 at 60** minutes. Expect: the Progressor sheet's instruction ends with "बॉक्स केवल प्रश्न 1 और 2 में है। बाकी प्रश्नों के उत्तर खाली जगह पर लिखें।"; the Proficient sheet's with "प्रश्न 2 में वही करें जो प्रश्न में लिखा है।". **Print** the Progressor sheet: the sentence is on the paper.
2. Make a quick plan for **N1.2.3 at 45**: the Beginners' sheet (N0.2.4) shows rows of dots in fives ("● ● ● ● ●  ● ● ●"); print it: the gap is on the paper.
3. The report on the lab: `python scripts\pilot_daily.py --env-file backend\.env --include-demo`. Expect, in section 2, "Plan checks" with "the code repaired …" for the plans made in steps 1 and 2, and no line in To follow up for them.

## 1–2. Merge and gate

Note the revision serving now (the 30 Nov deploy) **before** anything changes: it is the rollback target.

```powershell
gcloud run services describe $SERVICE --region $REGION --format="value(status.traffic[0].revisionName)"
```

```powershell
cd C:\dev\Ankur-Saathi
git branch --show-current; git status --short; git fetch origin
git merge --no-edit lab/prompt-v2; git log --oneline -3
```

In a **separate window**, with the dummy key:

```powershell
cd C:\dev\Ankur-Saathi
$env:ANTHROPIC_API_KEY = "sk-dummy-never-used"
python scripts\run_tests.py --env-file backend\.env --pwa
cd pwa; npm run build; cd ..
```

- **Expected to fail:** `test_submission_check` only (commits after the 1 Nov deadline). `test_demo_seed` may fail on the date.
- `test_auth_flow`: if it fails, run it again alone (`python scripts\run_tests.py --env-file backend\.env --only auth_flow`); if it fails twice, stop.
- Anything else: stop.

## 3. Settings file (unchanged, but it still REPLACES every live setting)

`deploy/cloudrun-env.yaml` did not change since 30 Nov. Generate and look at it the same way, **in the window you deploy from**:

```powershell
(Get-Content deploy\cloudrun-env.yaml) -replace "PROJECT:REGION:INSTANCE", $CONN | Set-Content -Encoding ascii deploy\cloudrun-env.generated.yaml
Select-String -Path deploy\cloudrun-env.generated.yaml -Pattern "DB_HOST|AI_CAP|AI_CREDIT|AI_ALLOCATION|AI_RESERVE"
```

**Expect** what you saw on 30 Nov: `DB_HOST` starts with `/cloudsql/`; the four caps read 3 / 99 / 1 / 1; no `AI_CREDIT_EXPIRES`, `AI_ALLOCATION_USD` or `AI_RESERVE_*` line.

## 4. Deploy

```powershell
gcloud run deploy $SERVICE --source . --region $REGION --allow-unauthenticated --add-cloudsql-instances $CONN --env-vars-file deploy\cloudrun-env.generated.yaml --set-secrets "DB_PASSWORD=ankur-db-password:latest,SESSION_SECRET=ankur-session-secret:latest,ANTHROPIC_API_KEY=ankur-anthropic-key:latest" --timeout=300 --min-instances=0 --max-instances=3 --memory=1Gi --cpu=1 --concurrency=20
```

Then `/health` returns 200. A quiet time is best (late afternoon).

## 5. Jobs: the new image only

Their settings were updated on 30 Nov and have not changed; only the image:

```powershell
$IMAGE = gcloud run services describe $SERVICE --region $REGION --format="value(spec.template.spec.containers[0].image)"
gcloud run jobs update ankur-usage   --image=$IMAGE --region=$REGION
gcloud run jobs update ankur-nightly --image=$IMAGE --region=$REGION
gcloud run jobs execute ankur-usage --region=$REGION --wait
```

**Expect:** both updates succeed; the usage job completes and its report shows the caps $3 and $1, as on 30 Nov.

## 6. Smoke test on live

Your own test account, never a pilot teacher's.
- **Quick plan N1.2.4 at 60:** the two sentences of lab check 1, on the screen and on the printed Progressor sheet.
- **Quick plan N1.2.3 at 45:** dots in fives on the Beginners' sheet, on the screen and printed.
- **A plan made before today, printed:** open a plan your test account made on 30 Nov (or earlier) and print a sheet that has the box instruction or a long row of dots: it prints with the sentence and in fives, though the stored plan was made before the change.
- **App update (open since 26 Nov):** a phone that has the 30 Nov app shows "🔄 ऐप का नया संस्करण तैयार है" within a few minutes of opening it (the app is rebuilt with a new build stamp in every deploy). Tap Refresh.
- **Offline quick plans:** after the refresh, the Plan screen prepares its offline plans again (the library version changed).
- **No AI plan needed:** the AI path gets the same checks as the quick plan; nothing in it changed otherwise.

## 7. If something is wrong

Roll back by traffic to **the revision you noted in step 1–2** (the 30 Nov deploy):

```powershell
gcloud run services update-traffic $SERVICE --region=$REGION --to-revisions=REVISION-NAME=100
```

It has the same settings, and nothing in the database changes (a plan stored with `_checks` is read normally by the old code, which ignores that key), so a rollback is safe. Do **not** roll back further than the 30 Nov revision without reading `docs/RELEASE_30NOV.md` section 7.

## 8. After it is live

- `git push origin main`.
- First hour: the logs for `httpRequest.status>=500`.
- **Tell the pilot teachers:** close and reopen the app twice (or tap Refresh when the app offers it); a corrected worksheet instruction now names the questions that have the box.
- **Tell Vaishnavi:** the three instruction sentences and the 5 library corrections are live (review list: `self_corrections_review.xlsx`); rows of dots are now drawn in fives.
- Next morning: `.\scripts\pilot_report.ps1`: section 2 has "Plan checks" for the plans made after the deploy (the ones before show as "made before the checks were kept"); anything under To follow up with "read the plan before it is taught" is a plan to open.
