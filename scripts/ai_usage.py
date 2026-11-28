#!/usr/bin/env python3
"""
Where the AI spending stands (docs/AI_BUDGET.md).

  python scripts/ai_usage.py status    --env-file backend/.env
  python scripts/ai_usage.py calibrate --env-file backend/.env --actual-usd 12.40 [--since 2026-10-20]

status     what the meter has counted (calls and the estimated cost), by kind, by model and by day, today's spend against the daily caps, and the
           accounts that spent most today. The prepaid BALANCE is not known to the app: read it in the Anthropic Console.
calibrate  the meter counts tokens and multiplies by the prices in the settings (AI_PRICE_*). If you know what was ACTUALLY spent over
           the same period (the Console's usage page), this says how far the prices are off and what to set them to.

The settings are read from the environment, and from the --env-file (AI_* lines as well as the database ones).
Requires: pip install asyncpg
"""

import argparse
import asyncio
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, os.path.dirname(__file__))

import anchor_common as ac


def load_env(path):
    """Put KEY=VALUE lines of the env file into the environment (without overriding what is already set)."""
    if not path or not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip().upper(), v.strip().strip('"').strip("'"))


def money(x):
    return f"${x:,.2f}"


async def cmd_status(db, args):
    from app.core.config import get_settings
    from app.services import ai_budget as ab
    s = get_settings()
    try:
        st = await ab.status(db)
    except Exception as e:
        if e.__class__.__name__ == "UndefinedTableError":
            sys.exit("The AI meter table is missing: run  psql -f db/schema/10_ai_usage.sql  and restart the backend. Until then NOTHING is metered or capped.")
        raise
    print(f"AI spending                  (the AI is {'ON' if s.ai_enabled else 'OFF'}; the prepaid balance is in the Anthropic Console)")
    print(f"  metered in all             {money(st['metered'])}      in {st['calls']} calls " + ", ".join(f"{k} {n}" for k, (n, _) in st["by_kind"].items()))
    print(f"  today                      {money(st['today'])}      (daily caps: whole app {money(s.ai_cap_global_daily_usd)}, school {money(s.ai_cap_school_daily_usd)}, teacher {money(s.ai_cap_teacher_daily_usd)}, each shared demo account {money(s.ai_cap_shared_demo_daily_usd)})")
    from app.services import model_prices as mp
    print("  by model (each priced at its own rates, USD per million tokens: input / output / cache read / cache write)")
    for m, (n, c) in sorted(st["by_model"].items(), key=lambda t: -t[1][1]):
        p = mp.prices_for(m)
        print(f"    {str(m or '(no model recorded)'):<22} {n:>5} calls  {money(c):>9}   {' / '.join(f'{x:g}' for x in p)}  from {mp.source_of(m)}")
    if st["days"]:
        print("\n  last days (India time)")
        for d, n, c in st["days"]:
            print(f"    {d}  {n:>4} calls  {money(c):>9}")
    if st["top_today"]:
        print("\n  most spent today")
        for t, n, c in st["top_today"]:
            print(f"    account {t}...  {n:>3} calls  {money(c):>8}")


async def cmd_calibrate(db, args):
    from app.core.config import get_settings
    from app.services import ai_budget as ab
    s = get_settings()
    if args.actual_usd is None:
        sys.exit("--actual-usd is required: what was really spent over the same period")
    where, params = "TRUE", []
    if args.since:
        where, params = "created_at >= $1", [datetime.fromisoformat(args.since).replace(tzinfo=ab._tz())]
    rows = await db.fetch(f"SELECT model, {await ab._sums(db)}, count(*) AS n FROM ai_usage WHERE {where} GROUP BY model", *params)
    metered = ab._rows_cost(rows)
    print(f"The meter counted {sum(r['n'] for r in rows)} calls: {sum(r['i'] for r in rows):,} input and {sum(r['o'] for r in rows):,} output tokens.")
    print(f"At each model's prices (backend/app/services/model_prices.py) that is {money(metered)}.")
    if metered <= 0:
        sys.exit("Nothing metered in that period, so there is nothing to compare.")
    f = args.actual_usd / metered
    print(f"What was actually spent: {money(args.actual_usd)}  ->  the prices are {'too low' if f > 1 else 'too high'} by a factor of {f:.2f}.")
    print("Correct a model's prices with AI_MODEL_PRICES (JSON {\"model\": [in, out, cache_read, cache_write]}) or in model_prices.py, taking the real")
    print("per-million prices from Anthropic's pricing page. History is re-priced automatically, because tokens are what is stored.")


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "calibrate"])
    ap.add_argument("--actual-usd", type=float, help="calibrate: what was really spent in the period")
    ap.add_argument("--since", help="calibrate: count only calls since this date (YYYY-MM-DD)")
    ac.add_db_args(ap)
    args = ap.parse_args()
    load_env(getattr(args, "env_file", None))
    db = await ac.connect(args)
    try:
        await {"status": cmd_status, "calibrate": cmd_calibrate}[args.command](db, args)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
