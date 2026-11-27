# Release checklist: lab/prompt-v2 → main (25 Nov 2026)

Builds on `docs/RELEASE_PROMPT_V2.md` (steps 1–8). This release is **12 commits on top of `main` (`516e1f3`)** with **no changes** to `db/`, `deploy/`, requirements or the Dockerfile. `scripts/` gains one file, `scripts/pilot_daily.py` (the read-only pilot day report, `docs/PILOT_DAILY.md`): it is not part of the image and is run by hand. Nothing new goes into the settings file.

What is in it (and, added 26 Nov: the app-update notice with a minimum build): answer keys computed by code (and kept with the plan), code judging plain-sum photo answers, the offline Review (decisions, marks, reading scores), the session fix (renewal, no wipe on expiry), and teacher self-marking.

## Before the merge: on the lab, with a real phone

1. **Offline Review.** In airplane mode mark a few children (A / PA / NA) and enter one reading score. Reopen the app, reconnect, and check each entry arrives once. Enter the same child's reading score twice: only the newest should show in Progress.
2. **Teacher marking.** On a worksheet group switch to "I'll mark them myself". Mark one child online and one in airplane mode, with a wrong answer and a picked mistake. Check the child counts as done, then look at the class summary and Progress.
3. **Session ending.** Make an expired token for a lab teacher:
   - The lab backend must have `SESSION_SECRET` set in `backend\.env` (any made-up lab value; restart it, then sign in again). Without it each process signs with its own key and the server rejects the token as invalid, not expired.
   - Sign in as the lab teacher first and let the plans prepare. Find the teacher's `pin_version` (`pv`; 1 for the lab accounts so far).
   - From `backend`, with the same `SESSION_SECRET` in the environment: `venv\Scripts\python -c "import time; from app.services import auth_service as a; print(a.make_token({'tid':'<teacher id>','role':'teacher','pv':1,'mcp':False,'auth_at':int(time.time())-3600*200}, hours=-1))"`
   - In the browser console: `localStorage.setItem('ankur_token','<that token>')`, reload, open the Review (a tab that asks the server; a plan already cached makes no request).
   - **Expect:** a 401 with `"code":"expired"` and the "sign-in has ended" banner, prepared plans still there (offline too). Same teacher signs in again: nothing lost. A different teacher signs in: the first one's plans are gone.
4. **Session renewal.** Sign in and watch the Network tab. `POST /api/auth/refresh` should return 200 soon after opening, and not again within 12 hours.

## 1–2. Merge and gate

```powershell
cd C:\dev\Ankur-Saathi
git branch --show-current; git status --short; git fetch origin
git merge --no-edit lab/prompt-v2; git log --oneline -3
```

In a **separate window**, with the dummy key set:

```powershell
python scripts\run_tests.py --env-file backend\.env --pwa
cd pwa; npm run build
```

Expected failures: `test_submission_check` only (and possibly `test_demo_seed`, on the date). Anything else: stop.

## 3–5. Settings, deploy, jobs

- Regenerate `deploy\cloudrun-env.generated.yaml` as before. `SESSION_MAX_DAYS` defaults to 30; add it to `deploy\cloudrun-env.yaml` only to change it.
- `gcloud run deploy` as before.
- **Repoint `ankur-nightly` and `ankur-usage` at the new image.**
- Pick a quiet time (the logs show activity mid-morning and late evening; late afternoon is likely safest).

## 6. Smoke test on live (needs the new AI key in place)

- **Plans:** make the quick plan at 45 and 60 minutes. At 45 the blocks read 5, 16, 2, 14, 1, 7 and add up to the session. Make one AI plan; the server log should show no "Minutes:" or "Answer key:" lines unless something was fixed.
- **Photo path (regression):** run one real batch with answers you know. "Answer check:" lines in the log mean the code overrode a mark; the child's evidence holds `answer_overrides`.
- **Scoring (core only):** mark one child with 1 of 3 core right and an extra right: the line shows 33% core with "Extras (not in the score): 1 of 1 right", not 50%. Levels of children who relied on extras may now come out one level lower; old results keep their scores.
- **Teacher marking:** mark one child with a wrong answer and a picked mistake. Open Progress, the class summary and the next plan's re-teach suggestion.
- **Offline Review:** repeat check 1 from the lab list on the live app.
- **Session:** `POST /api/auth/refresh` appears in the logs after a sign-in. The live token life is still 168 h.
- **First sign-in after the update** clears a phone's prepared plans once; they download again.
- **App update notice:** leave `MIN_CLIENT_BUILD` unset (0, no limit) for this release. After deploy, open the app on a phone that has the OLD version: close and reopen it twice to get the new one (the old copy has no update notice). From then on a later release shows "a new version is ready". `/health` shows no `X-Min-Client-Build` header while the limit is 0.
- **Jobs:** `gcloud run jobs execute ankur-usage --region=$REGION --wait`, then read its log.
- **AI key:** a plan with the real AI works, or the "AI is not available" banner shows.

## 7. If something is wrong

Roll back by traffic revision as in the old note, with this caution:

- **Prefer fixing forward** for the session or offline-queue changes. A phone may already hold the new app while the old server has no `/review/mark-sheets` route; marks queued then would be refused and kept on the phone.
- A rollback never touches the database, and the new fields stored in plans and evidence are harmless to the old code.

## 8. After it is live

- `git push origin main`.
- First hour: check the logs for `httpRequest.status>=500`, and the `auth_events` table for the pilot sign-ins.
- **Tell every teacher:** after the update, close the app and open it again twice (a phone keeps running the old copy until then).
- **Tell Vaishnavi:** the optional marking-yourself way; saving offline; the "sign-in has ended" banner; and that the first sign-in after the update re-downloads plans.

## Confirm first

- The new AI key is in Secret Manager (`ankur-anthropic-key`) and the containers restarted.
- The lab checks above are done on a real phone. Nothing in this release has run on one yet.
