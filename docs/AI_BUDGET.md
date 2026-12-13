# The AI spending

Since **28 Nov 2026** the AI is paid for from the owner's own **prepaid Anthropic balance**, added a few dollars at a time as the pilot needs it. (Until then it ran on the hackathon credit, a fixed pool with a reserve for evaluators and an expiry date; those rules were removed from the code.) Every call to the AI is **metered** and **capped per day**, and when a cap is reached, or the balance is gone, the app keeps working as far as it honestly can.

## What the app does and does not know
- **It knows what it has spent**: every call records its tokens, per teacher and school; money is computed from them at the current prices of the model that made the call.
- **It does not know the balance.** The Anthropic Console does. When the balance is gone the provider refuses the call (the server answers 503 `ai_unavailable`) and the Plan screen offers the quick plan, which costs nothing. So running out costs an AI plan, not a working app.
- The meter is an **estimate**. Compare it with the Console's usage page now and then (`calibrate`, below).

## What is enforced (code: `backend/app/services/ai_budget.py`; settings in `deploy/cloudrun-env.yaml`)
All caps are per **India day** (the day changes at midnight India time) and per **account** unless stated.

| Rule | Live setting (28 Nov 2026) | What happens when it is hit |
| --- | --- | --- |
| Whole app, all users together | `AI_CAP_GLOBAL_DAILY_USD` $3 | The kill switch for the day: no AI plans for anyone |
| School | `AI_CAP_SCHOOL_DAILY_USD` 99 (none) | Stops that school only. **0 would block everything**: use a large number for "no cap" |
| Teacher | `AI_CAP_TEACHER_DAILY_USD` $1 | Stops that teacher only (about 7 AI plans) |
| Each shared demo account (fixed password: MPT101 to MPT106, MPA101) | `AI_CAP_SHARED_DEMO_DAILY_USD` **0** (since 13 Dec 2026; was $1) | 0 = **no AI for the public demo accounts**: every plan is a quick plan from the ready-made pieces, worksheet photos are not read, and the app says so plainly (reason `demo_no_ai`). A positive value gives each demo account that allowance again |
| Switch | `AI_ENABLED=false` | Every live call stops (recorded plans are still served) |
| Operator mode (the batch run) | | Skips the daily caps |

**Plans:** when a limit stops a plan, a **recorded plan for the same skill** (`db/seeds/sample_plans/<skill>.json`, a real earlier output) goes through the same checks and repairs as a fresh one, is built for the teacher's own groups, and is labelled "sample plan". A skill with no recorded plan says why it cannot run and which skills do have samples. **Photos** cannot be faked: the analysis says the limit was reached.

**Metering:** a reply that cannot be read is still counted, because it was paid for. Money is computed from tokens with the **current prices of the model that made each call** (`backend/app/services/model_prices.py`; every meter row records its model), so plans and photos on different models are each priced right, and correcting a price corrects every past estimate.

## Adding money
Add the balance in the Anthropic Console. **Nothing needs changing in the app**: there is no total to raise. If a cap bites in the pilot, raise it with
`gcloud run services update ankur-saathi --region=asia-south1 --update-env-vars=AI_CAP_TEACHER_DAILY_USD=2` (a new revision, no rebuild), and put the same value in `deploy/cloudrun-env.yaml`: **a redeploy REPLACES the live settings with that file**.

## The prices are an assumption until checked
The defaults ($2 per million input tokens, $10 per million output) are estimates. Take the real per-million prices for your model from Anthropic's pricing page and correct the model's line in `model_prices.py`, or, without a code change, set `AI_MODEL_PRICES` (JSON `{"model": [input, output, cache read, cache write]}`). The `AI_PRICE_*` settings are the fallback for a model not in that table. If you know what was actually spent over a period (the Console), `scripts/ai_usage.py calibrate --actual-usd X` says how far off the prices are.

## Operator commands
```
python scripts/ai_usage.py status    --env-file backend/.env      # calls and estimated cost, by kind / model / day, today against the caps
python scripts/ai_usage.py calibrate --env-file backend/.env --actual-usd 12.40
python scripts/pilot_report.ps1                                   # the pilot day report: AI use by account is section 3
python scripts/batch_generate.py --save-samples                   # the 101-skill run, saving each clean plan as a recorded sample (it reads backend/.env itself: there is no --env-file option)
```
On the live database `status` runs as the Cloud Run job `ankur-usage` (`gcloud run jobs execute ankur-usage --region=asia-south1 --wait`). **A job keeps its own copy of the settings from when it was created**: after changing settings, update it too (`gcloud run jobs update ankur-usage --region=asia-south1 --env-vars-file deploy\cloudrun-env.generated.yaml`).

## Tests
`backend/tests/test_ai_budget_rules.py` (arithmetic, and that the retired fixed-pool rules are gone), `test_ai_budget_flow.py` (every cap, the fallback and the API answers on a scratch school; it only deletes its own rows), `test_ai_unavailable.py` (a provider refusal becomes the plain 503), and `test_ai_calls_are_metered.py` (fails if any paid call is added without being checked and metered, or if the old unmetered call becomes reachable).

## Not built
- Plan generation in the background (so a dropped connection during the 60 to 80 seconds does not waste a paid plan).
- An automatic comparison of a cheaper model on photo reading, which should be judged with the scored photo test.
- A limit per network address, and an alert when spending is high (today you run `status`, or watch the Console).
- Recorded plans for all 101 skills: only six are kept on purpose (N0.1.1, N2.2.1, N2.3.2, L2.3.1, L2.5.1 and L2.7.2): the demo skill for each way of recording a review (photo, observation, reading aloud) and two Hindi plans.
