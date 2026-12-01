# Release checklist: lab/prompt-v2 → main (30 Nov 2026)

Same steps as `docs/RELEASE_25NOV.md` (which builds on `docs/RELEASE_PROMPT_V2.md`). This release is **15 commits on top of `main` (`81e400c`)**, this note included, the first since 26 Nov.
No database schema change, no new requirement, no Dockerfile change. The image changes in `backend/`, `prompts/`, `pwa/`, `db/seeds/library/` (the anchor bank file and one corrected piece) and `deploy/`.

**Why now:** the education lead looked at the anchor bank and asked for it to go to the pilot teachers for feedback.

## What is in it

| For whom | Change |
| --- | --- |
| Teachers (quick plan) | **Anchor bank:** quick plans use only the 28 settings of `db/seeds/library/BANK.json` (12 Maths, 16 Hindi). AI plans are unchanged (all 14 AI templates). |
| Teachers (every plan) | Worksheet labels: a question labelled with a mistake must be able to show it (the teen-number label on 48 and 81 is gone). Materials list said once, no "copy the worksheet" without a printer. Stray letters inside Hindi repaired ("बोर्D" → "बोर्ड"), or named in the server log. |
| Teachers ("Why this plan?") | A quick plan names its own story (not "Place Value Treasure Hunt") and no longer names a re-teach template its lessons do not follow. |
| Teachers (screens) | Observation panel: A / PA / NA badges no longer wrap; a "colour with real objects" line for N0.1.1. Plan screen: with no children registered, a line says a plan made now is a guess. |
| Teachers (Balvatika sorting) | N0.1.1 sheets use shape, size and fill, never colour, on paper and on the board (stored plans are cleaned when shown and printed). |
| Operator | AI spending: the hackathon pool rules are gone from the code; the daily caps are the only brake. Pilot tools (`pilot_report.ps1 -Script`, `class_levels.py`, `export_plans.py`, `export_anchors_xlsx.py`): run by hand, never by the app. |

## Before the merge: on the lab (no AI credit)

1. Make a **quick plan** (⚡) for N1.2.4 at 60 minutes. Expect: the anchor is a bank story; "Why this plan?" names that story and says "from the library (no AI)"; the codes line starts with the story's key and has no `INT-` code; the materials list ends with one line for board, chalk and slates, and has one "प्रिंटर नहीं है" line.
2. Make a quick plan for a **Hindi** skill (for example L1.3.2): the story is one of the 16 Hindi bank settings.
3. On a teacher with **no children**: the Plan screen shows the "upload your register" card with the new line "अभी बनी योजना अंदाज़े से बनेगी…".
4. Open the **Teach screen** of an N0.1.1 plan: the observation panel shows the colour line, and the badges sit in one column.

## 1–2. Merge and gate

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
- **Watch:** `test_auth_flow` failed one check once in the lab on 30 Nov ("a valid session is renewed"), then passed 4 times in 4. If it fails, run it again alone (`python scripts\run_tests.py --env-file backend\.env --only auth_flow`); if it fails twice, stop.
- Anything else: stop.

## 3. Settings file (it REPLACES every live setting)

Set the variable block (`$SERVICE`, `$REGION`, `$CONN`: `deploy/DEPLOY.md` sections 0 and 3) **in the window you deploy from**.

```powershell
(Get-Content deploy\cloudrun-env.yaml) -replace "PROJECT:REGION:INSTANCE", $CONN | Set-Content -Encoding ascii deploy\cloudrun-env.generated.yaml
Select-String -Path deploy\cloudrun-env.generated.yaml -Pattern "DB_HOST|AI_CAP|AI_CREDIT|AI_ALLOCATION|AI_RESERVE"
```

**Expect:** `DB_HOST` starts with `/cloudsql/`; the four caps read 3 / 99 / 1 / 1; **no** `AI_CREDIT_EXPIRES`, `AI_ALLOCATION_USD` or `AI_RESERVE_*` line. The settings bridged on live on 28 Nov (`AI_CREDIT_EXPIRES=2027-12-31` and the rest) are dropped by this deploy, and the new code no longer reads them.
**Never deploy with `main`'s yaml from before the merge:** it holds `AI_CREDIT_EXPIRES: "2026-11-30"`, the date the old code stops every AI call.

## 4. Deploy

```powershell
gcloud run deploy $SERVICE --source . --region $REGION --allow-unauthenticated --add-cloudsql-instances $CONN --env-vars-file deploy\cloudrun-env.generated.yaml --set-secrets "DB_PASSWORD=ankur-db-password:latest,SESSION_SECRET=ankur-session-secret:latest,ANTHROPIC_API_KEY=ankur-anthropic-key:latest" --timeout=300 --min-instances=0 --max-instances=3 --memory=1Gi --cpu=1 --concurrency=20
```

Then `/health` returns 200. A quiet time is best (late afternoon).

## 5. Jobs: the new image AND the new settings

Both jobs still carry their copy of the settings from 20 Nov (with the old credit date). This time update the settings too:

```powershell
$IMAGE = gcloud run services describe $SERVICE --region $REGION --format="value(spec.template.spec.containers[0].image)"
gcloud run jobs update ankur-usage   --image=$IMAGE --region=$REGION --env-vars-file deploy\cloudrun-env.generated.yaml
gcloud run jobs update ankur-nightly --image=$IMAGE --region=$REGION --env-vars-file deploy\cloudrun-env.generated.yaml
gcloud run jobs describe ankur-usage --region=$REGION --format="yaml(spec.template.spec.template.spec.containers[0].env)" | Select-String "DB_PASSWORD|ANTHROPIC|AI_CAP|AI_CREDIT"
gcloud run jobs execute ankur-usage --region=$REGION --wait
```

**Expect:** `DB_PASSWORD` still listed as a secret (the jobs were created with it only: they never call the model, so they have no `ANTHROPIC_API_KEY`, and that is right), the caps 3 / 99 / 1 / 1, no `AI_CREDIT`; the usage job's log shows "AI spending" with today against the caps.
If the secret is gone from a job: `gcloud run jobs update <job> --region=$REGION --set-secrets "DB_PASSWORD=ankur-db-password:latest"`.
Run `ankur-nightly` after the marking test below (it resets the demo data, never the pilot's).

## 6. Smoke test on live

Use a demo or test account, never a pilot teacher's.
- **Quick plan** (no AI) for N1.2.3 at 45 and N1.2.4 at 60: the lab checks 1 and 2 above. Blocks at 45: 5, 16, 2, 14, 1, 7.
- **One AI plan** (about $0.11): it works, its anchor is still an AI template, and the server log shows the new lines only when they fixed something ("Diagnostic fit:", "Materials:", "Stray letter:").
- **Scoring (still open from 26 Nov):** mark one child with 1 of 3 core right and an extra right: "33% core", extras shown apart, not 50%.
- **A real photo batch (still open):** answers you know; "Answer check:" lines in the log when the code overrode a mark.
- **Offline Review on a real phone (still open):** mark in airplane mode, reconnect, each entry arrives once.
- **Offline quick plans:** sign in on a phone that prepared plans before: the Plan screen prepares them again (the library version changed with the bank).
- **App update:** a phone with the 26 Nov app shows "a new version is ready" (`MIN_CLIENT_BUILD` stays unset).

## 7. If something is wrong

Roll back by traffic revision (`deploy/DEPLOY.md`) to **`ankur-saathi-00039-txl`**: it is the old code WITH the 28 Nov settings bridge (`AI_CREDIT_EXPIRES=2027-12-31`), and a revision keeps its own settings. Nothing in the database changes, so a rollback is safe.
Do not roll back to an older revision: the old code reads `AI_CREDIT_EXPIRES`, and those revisions have 2026-11-30, so every AI call would stop.

## 8. After it is live

- `git push origin main`.
- First hour: the logs for `httpRequest.status>=500`; `auth_events` for the pilot's sign-ins.
- **Tell the pilot teachers:** close and reopen the app twice; quick plans now use a set of stories the team has chosen, and we want to hear if a story is hard to follow, too easy, or leaves a group out.
- **Tell Vaishnavi:** the bank is live for quick plans only (AI plans move later); 16 bank settings still carry a colour word (list in the review workbook); the N0.1.1 sample sheet to re-read; the colour line in the observation panel to approve; PLA001's temporary password.
- Next morning: `.\scripts\pilot_report.ps1` for the day.

## What happened (30 Nov – 1 Dec)

- Lab checks, merge and gate (only `test_submission_check` failed, as expected), settings file, deploy (`/health` 200), both jobs updated (usage report: caps $3 and $1): all as above.
- Smoke test on an own test account (not a pilot one): quick plans N1.2.3 at 45 and N1.2.4 at 60, one AI plan, and scoring ("33% core") all as expected. `ankur-nightly` not run by hand (it resets demo accounts only); its scheduled run is the check.
- **Skipped, still open:** offline quick plans preparing again, offline Review in airplane mode, a real photo batch.
- **Update notice: not testable this time.** The phone at hand had a copy from before 24 Nov (no quick plans), older than the notice itself (26 Nov), so it can only update by being closed and opened again (twice). The notice shows first at the NEXT release, on phones that have this one.
- `main` pushed; no 5xx in the first hour.
