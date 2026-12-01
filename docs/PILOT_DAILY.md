# The pilot's day at a glance (`scripts/pilot_daily.py`)

A **read-only** report of one day of the pilot (India time): who signed in, the plans made, the AI use, the review work, where the children stand, and a short list to follow up. It only `SELECT`s: no AI, nothing is written, so it is safe to run at any time. Built 26 Nov (handover item 28); the page for the same numbers is a later step.

```powershell
python scripts/pilot_daily.py --env-file backend/.env                       # today, every real school
python scripts/pilot_daily.py --env-file backend/.env --date 2026-11-25     # another day
python scripts/pilot_daily.py --env-file backend/.env --school PILOT-01     # one school
python scripts/pilot_daily.py --env-file backend/.env --include-demo        # also the demo and test accounts (left out by default)
```

**On the live database**, use the one-command wrapper from your own machine (never as a Cloud Run job):

```powershell
.\scripts\pilot_report.ps1                          # today, every real school
.\scripts\pilot_report.ps1 -Date 2026-11-26         # another day
.\scripts\pilot_report.ps1 -School PILOT-01         # one school
.\scripts\pilot_report.ps1 -OutFile C:\dev
eport.txt   # also keep a copy (employee codes: keep it private)
.\scripts\pilot_report.ps1 -DryRun                  # show what it would do, contact nothing
```
It looks up the database, reads its password from Secret Manager (never shown, never written to a file), starts the Cloud SQL Auth Proxy on port 5433, runs the report, then stops the proxy and forgets the password. **Needs once:** the gcloud CLI signed in to the project (`gcloud auth login`), and `cloud-sql-proxy.exe` (version 2) on the PATH, in `C:	ools`, or given with `-ProxyPath`. The proxy uses the gcloud sign-in (`--gcloud-auth`), so no separate login is needed. The first section should list the real pilot accounts (for example PLA001): that shows it reached the live database. A page for school leaders to see their own school's report is a later step (it needs the consent wording checked first).

## What it shows
| Section | What |
| --- | --- |
| 1. Accounts | each account: school, role, children, sign-ins today (first and last time), wrong passwords, when last active, and a note (locked, temporary password, **never signed in**) |
| 2. Plans made today | every plan: time, teacher, subject, skill, length, **source** (`ai`, `library` = the quick plan, `library_offline` = made on a phone with no signal, `sample` = the AI limit was reached), how long it took, the day it is for. Then **Plan checks** (plans made from 1 Dec): what the code repaired (materials, dots in fives, instruction completed, stray letters, diagnostic labels) and every warning left, said once with the plans it was in; `!` marks a warning a teacher would trip over |
| 3. AI use today | calls and the meter's estimated cost, by kind and by account (the budget itself: `scripts/ai_usage.py status`) |
| 4. Review work | per teacher: children checked, by photo, marked by the teacher on the screen, observed or read aloud, the levels given (A / PA / NA), the first judgments and final decisions, and the photo batches sent to the AI |
| 5. Class summary | per skill, how many children are achieved / partly / not yet (counts only) |
| 6. To follow up | never signed in; quiet for 3 days or more; locked; 3 or more wrong passwords; **a temporary password still set after a sign-in** (they may not have finished choosing their own PIN); a plan that came from the sample; review work with no plan stored for that day; **a plan with a warning a teacher would trip over** (a stray letter left in the Hindi, a sheet that can no longer catch its mistake, a question with no answer, a self-correction left in the text): read that plan before it is taught |

## Privacy
Accounts are shown by employee code. **Children appear only as counts**: no name (the server holds none) and no roll number. To look at one child or one plan, use the app as that teacher on a test account. `backend/tests/test_pilot_daily.py` checks that the script only reads and never selects a roll number or the names table.

## Notes
- Plan checks: each plan keeps what the checks found in `plan_content._checks` (`services/plan_service.plan_checks`), never shown to the teacher. A plan made before 1 Dec has none and is counted as 'made before the checks were kept'. Most warnings left come from stored library pieces, so the same lines come back each time a piece is used (the 5 real self-corrections were corrected and the check tuned on 1 Dec). 'The question states its own answer' is shown but not followed up: it also fires on multiple-choice questions and on observed items where the teacher draws the number.
- For a past day the headings name the date ("Plans made on 26 Nov"), not "today".
- **One plan is kept per teacher, subject and day.** Making a plan again REPLACES the earlier one (its content, source and time taken), but the Time shown stays that of the first. So a teacher can have 2 AI calls in section 3 and a quick plan in section 2: they made two AI plans and then a quick plan, and only the last is kept. The report says so in a "Note" line under the plans (first seen on the 26 Nov pilot day, PLT001). A plan first made on an earlier day and made again today is not listed under today.
- The day runs from 00:00 to 24:00 India time. A plan is counted on the day it was **made** (its own "For" date may differ).
- `Last active` is the account's last recorded use. A teacher who signed in but used nothing may show as active.
- AI costs are the meter's estimate, not an invoice.
- A failed AI call that was never metered does not appear in section 3; a plan that fell back to the library or the sample shows in section 2 and 6.

## Two more read-only tools, through the same wrapper
`pilot_report.ps1 -Script <file> -ScriptArgs ...` runs another read-only script from `scripts\` through the same proxy and password handling.
- `-Script class_levels.py [-ScriptArgs "--school","PILOT-01-PFA"]`: per account, how many children are registered and how many have a level in each subject (beginner / progressor / proficient, where it came from, when it was set). Counts only. A plan with no levels has empty groups and guesses the Beginner and Proficient skills.
- `-Script export_plans.py -ScriptArgs "--skills","N1.2.3,N0.2.4","--since","2026-11-25","--out-dir","C:\dev\plan_review"`: the stored plans for those skills (a plan's target or any group's target) as `plans.json` and a printable `plans.html`, to review plan quality against a teacher's own materials. Plan text only; children as counts; teachers by code. Keep the folder private and outside the repository.
