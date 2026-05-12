# Automation

The daily refresh originally runs as a scheduled agent on [Zo Computer](https://zo.computer). This folder documents that automation and provides a portable cron-based equivalent for any other Linux host.

## How the production version works (Zo)

A Zo agent fires at **6:00 AM America/New_York, Monday–Saturday** and runs a single shell command:

```bash
python3 /path/to/historical-index-api/ingest/update_indices.py
```

The agent definition is in [`zo-agent.json`](./zo-agent.json). The key fields:

- **`rrule`**: `FREQ=DAILY;BYHOUR=6;BYMINUTE=0;BYDAY=MO,TU,WE,TH,FR,SA` (`DTSTART` is anchored in `America/New_York`)
- **`instruction`**: a natural-language prompt that tells the Zo agent to run the update script and verify the result

> A Zo agent isn't a cron line — it's a scheduled LLM session that follows a natural-language prompt. The prompt can do things plain cron can't (verify the result, diagnose a failure, notify on errors), but the *behavior* is equivalent to "run this script daily." For users who don't have Zo, the cron form below is fully sufficient.

### Importing the agent into your own Zo

If you also use Zo Computer, you can recreate this agent by feeding `zo-agent.json` to the `create_agent` tool. Adjust the `instruction` path to wherever you've checked the repo out.

## Portable equivalent: plain cron

`cron-example.sh` is a drop-in shell wrapper. To install:

```bash
# 1. Make the wrapper executable and edit paths to match your checkout
chmod +x cron-example.sh

# 2. Add to crontab — runs at 6:00 AM Eastern, Mon–Sat
crontab -e
# Append:
# 0 6 * * 1-6 TZ=America/New_York /path/to/historical-index-api/automation/cron-example.sh >> /var/log/index-update.log 2>&1
```

Or, if your host runs in UTC and you don't want to think about DST, schedule for 22:00 UTC (after the US 4 PM ET close in winter; trade off a couple of hours of staleness in summer):

```cron
0 22 * * 1-6 /path/to/historical-index-api/automation/cron-example.sh >> /var/log/index-update.log 2>&1
```

## Why 6 AM ET (Mon–Sat), not at the close?

yfinance backfills the closing print roughly 30–60 minutes after the bell, but the next-morning pull is more reliable — it gives Yahoo time to finalize adjustments and avoids the rare intraday glitches. The Saturday run is a belt-and-suspenders catch-up for any Friday miss.
