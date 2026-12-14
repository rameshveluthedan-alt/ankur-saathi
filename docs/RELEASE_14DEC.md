# Release checklist: lab/anchor-fixes → main (14 Dec 2026)

Same steps as `docs/RELEASE_1DEC.md`, **with one settings change and one live database step**. This release is **11 commits on top of the 11 Dec English release (`0ee0de3`)**, up to `8ae8201`. `main` is already fast-forwarded to `8ae8201` and pushed; two more commits follow it: the rebuilt search index (`db/seeds/content/embeddings.json`) and this note. **Fast-forward `main` to them before deploying**, so the image carries the new index.
No database schema change, no new requirement, no Dockerfile change, no change in `pwa/`. The image changes in `backend/`, `prompts/`, `db/seeds/` (the block library, Hindi and English, and the knowledge-library seeds) and `deploy/cloudrun-env.yaml`.

**Why now:** the education lead (Vaishnavi) has reviewed the anchor scenes and their Hindi wording, and the public demo accounts should stop spending AI credit.

## What is in it

| For whom | Change |
| --- | --- |
| Teachers (quick plans) | **Anchor scenes follow the content rules:** white chalk only, respectful Hindi for elders (दादी … हैं), realistic quantities. Five scenes redrawn: the bangle stall (big, small and thick bangles), the tailor's measuring table, the new house (was the hut), the kite workshop (a windy day instead of Makar Sankranti), the farm and मंडी (25, 30 and 50 kg sacks). All 42 of their tasks follow the new boards. |
| Teachers (quick plans) | **Three scenes after the education lead's review:** the sweet shop is no longer tied to Diwali (त्योहार वाली मिठाई की दुकान; N2.4.2 marks the village मेला). The fishing pond (big, small and striped fish) and the kite fair (गाँव का पतंग मेला: big, small and long-tailed kites) come back into the bank. The bank now has **30 scenes, 13 maths and 17 Hindi**. Her Hindi wording corrections are in all three, and the stories open with "देखिए बच्चों". |
| Teachers (quick plans) | **Corrections from the anchor review:** garbled text, wrong letters, and tasks that did not match their board (making_rotis L3.7.2, आम with आ, N2.3.5, N3.6.2, N0.1.1 and others). Respectful Hindi in 25 more pieces and realistic numbers in 10 tasks. |
| Teachers (all plans) | **Show-me questions** that need a named colour drawn on the board are dropped (`cfu.py`). The top-up request carries the content rules, and the AI style prompts (Hindi and English) state them, so new AI plans follow them too. |
| Teachers (AI plans) | **The representative MP weekly plan's notes are no longer sent to the AI** as the state's guidance, nor shown as "State plan note", because no educator has checked them. The week's topic still is. A real state plan's notes are used again with no code change. |
| Teachers (Review, reading) | **Knowledge libraries** (needs the database step, section 6): white chalk in 10 mistakes, activities and materials; the honeybee passage corrected (RP-008); respectful Hindi in RP-004; the **true word count** of every reading passage (they were up to 18% high, which inflated words per minute). |
| Demo reviewers | **Demo accounts work without AI** (`AI_CAP_SHARED_DEMO_DAILY_USD: "0"`): MPT101 to MPT106 and MPA101. Both plan buttons give a quick plan; a skill the library cannot build gets a recorded sample plan if it has one, otherwise a plain message. Worksheet photos are not read ("This demo account works without AI…"). Tap marking and reading aloud work as before. **The practice account MPT199 keeps its AI on purpose** (for the operator's own tests and demos), within the teacher and global daily caps. |
| Teachers (Review, reading) | **The search index is rebuilt** for the corrected text (151 vectors; RP-003, RP-004, RP-008, INT-LIT-001 and TLM-006 are new). The nightly job loads it after section 6. |
| Phones | **The library's version changes**, so every phone prepares its offline plans again the next time it is online. |
| Operator (scripts, not in the app) | `export_anchors_xlsx.py`, `export_knowledge_xlsx.py`, `export_skill_review_xlsx.py` (review workbooks for the education lead), `export_portal_data.py` (the portal explorer's data), `content_fixes_12dec.py` (section 6). |

## 1–2. Gate (the merge is done)

Note the revision serving now (the 11 Dec deploy) **before** anything changes: it is the rollback target.

```powershell
gcloud run services describe $SERVICE --region $REGION --format="value(status.traffic[0].revisionName)"
```

```powershell
cd C:\dev\Ankur-Saathi
git branch --show-current; git status --short; git log --oneline -1      # main, clean, this note's commit (after the embeddings commit)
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

## 3. Settings file (CHANGED: one line)

`deploy/cloudrun-env.yaml` changed: `AI_CAP_SHARED_DEMO_DAILY_USD` is now `"0"` (was `"1"`). The deploy reads the **generated** copy, so generate it again, **in the window you deploy from**:

```powershell
(Get-Content deploy\cloudrun-env.yaml) -replace "PROJECT:REGION:INSTANCE", $CONN | Set-Content -Encoding ascii deploy\cloudrun-env.generated.yaml
Select-String -Path deploy\cloudrun-env.generated.yaml -Pattern "DB_HOST|AI_CAP|AI_CREDIT|AI_ALLOCATION|AI_RESERVE"
```

**Expect:** `DB_HOST` starts with `/cloudsql/`; the caps read global 3, school 99, teacher 1, **shared demo 0**; no `AI_CREDIT_EXPIRES`, `AI_ALLOCATION_USD` or `AI_RESERVE_*` line. If the shared demo line still reads 1, the file was not regenerated: do not deploy.

## 4. Deploy

```powershell
gcloud run deploy $SERVICE --source . --region $REGION --allow-unauthenticated --add-cloudsql-instances $CONN --env-vars-file deploy\cloudrun-env.generated.yaml --set-secrets "DB_PASSWORD=ankur-db-password:latest,SESSION_SECRET=ankur-session-secret:latest,ANTHROPIC_API_KEY=ankur-anthropic-key:latest" --timeout=300 --min-instances=0 --max-instances=3 --memory=1Gi --cpu=1 --concurrency=20
```

Then `/health` returns 200. A quiet time is best (late afternoon).

## 5. Jobs: the new image only

The nightly reset's scripts did not change, but **the nightly job loads the search index from its own image**, so without this step it keeps loading the old `embeddings.json` (section 6). Do it right after the deploy:

```powershell
$IMAGE = gcloud run services describe $SERVICE --region $REGION --format="value(spec.template.spec.containers[0].image)"
gcloud run jobs update ankur-usage   --image=$IMAGE --region=$REGION
gcloud run jobs update ankur-nightly --image=$IMAGE --region=$REGION
```

**Do not run the nightly job by hand:** it would clear and re-seed the demo progress in the middle of the day. It runs by itself at 01:30 IST.

## 6. The live database: knowledge-library text (once)

The deploy does not change rows already in the database. `content_fixes_12dec.py` makes the same phrase swaps as the new seeds (white chalk, RP-003/004/008, the passages' word counts). Each swap is exact, so running it twice changes nothing. It goes through the Cloud SQL proxy, as the pilot report does:

```powershell
.\scripts\pilot_report.ps1 -Script content_fixes_12dec.py                          # dry run: lists every swap, writes nothing
.\scripts\pilot_report.ps1 -Script content_fixes_12dec.py -ScriptArgs @('--write')  # writes them
```

**Expect:** the dry run lists the swaps (white chalk in 10 entries, three passages' wording, every passage's word count) and says nothing was written. After `--write`, a second dry run finds nothing left to change.

**Search index (already rebuilt, in this release):** `db/seeds/content/embeddings.json` was made again on 14 Dec from the lab database after these same fixes (BAAI/bge-m3, same model revision, no AI credit): 151 vectors, every fingerprint matching the corrected text. Nothing to run by hand: the nightly job (01:30 IST) loads it into the live database. A vector loads only if its fingerprint matches the row's current text, so **run this section before that night's job**; if it waits, the five changed rows (RP-003, RP-004, RP-008, INT-LIT-001, TLM-006) are just left out of semantic search until the first nightly run after it. Nothing breaks either way.

To check the next morning: `.\scripts\pilot_report.ps1 -Script load_embeddings.py -ScriptArgs @('--check')` should show 151 of 151 loaded, none stale.

## 7. Smoke test on live

Use the demo or your own test account, never a pilot teacher's.
- **Demo account, no AI (MPT101):** the ⚡ quick plan works. "📋 आज की योजना बनाएँ" also gives a plan from the ready-made pieces within seconds. A worksheet photo is refused with "यह डेमो खाता AI के बिना चलता है… (This demo account works without AI…)". Tap marking works.
- **No spend from the demo:** `.\scripts\pilot_report.ps1 -Script ai_usage.py -ScriptArgs @('status')` (or the usage job's report) shows no new AI use by the demo school's fixed accounts after the deploy.
- **Practice account, with AI (MPT199):** optional, and it spends a little credit. An AI plan is made as before.
- **The anchor scenes:** make a few quick plans, maths and Hindi. A plan's scene can be the festival sweet shop (त्योहार वाली मिठाई की दुकान), the fishing pond or the kite fair (गाँव का पतंग मेला), and their boards use only white chalk. A redrawn scene (bangles, tailor, new house, kite workshop, farm) shows its new board.
- **App update and offline plans:** a phone with the old app shows "🔄 ऐप का नया संस्करण तैयार है" within a few minutes; tap Refresh. The Plan screen then prepares its offline plans again, because the library version changed.
- **Knowledge text (after section 6):** the reading passages show their new word counts.

## 8. If something is wrong

Roll back by traffic to **the revision you noted in step 1–2** (the 11 Dec deploy):

```powershell
gcloud run services update-traffic $SERVICE --region=$REGION --to-revisions=REVISION-NAME=100
```

The old revision has its own settings (the demo accounts get their $1 of AI back), and the old code reads everything in the database: the section 6 changes are text only. A rollback is safe and does not need section 6 undone.

## 9. After it is live

- First hour: the logs for `httpRequest.status>=500`.
- **Tell the pilot teachers:** close and reopen the app twice (or tap Refresh when it offers it). Some scenes have new boards, all in white chalk.
- **Tell Vaishnavi:** her anchor decisions and Hindi wording are live (the doc "Anchor scenes whose board must change", section "The three scenes in full (Hindi)").
- **Demo guide:** `docs/DEMO_ACCESS.md` already says the demo accounts work without AI. Check that the portal and anything you send reviewers says the same.
- Next morning: `.\scripts\pilot_report.ps1`, as usual. The AI usage report should show no AI use by the demo accounts apart from MPT199.
