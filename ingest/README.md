# Ingest scripts

Two Python scripts that produce and maintain the DuckDB files in `data/`.

| Script | Purpose | When to run |
|--------|---------|-------------|
| `update_indices.py` | Pull the latest trading day for all three indices via yfinance, append to DuckDB, recompute every indicator | Daily, after the US market close |
| `bootstrap.py` | Build a DuckDB from scratch by pulling decade-by-decade OHLCV from Stooq and computing the indicator table | One-time, only if you want to rebuild from sources (the repo already ships the built files) |

## Setup

```bash
cd ingest
pip install -r requirements.txt
```

## Daily refresh

```bash
# Update all three indices
python3 update_indices.py

# Or just one
python3 update_indices.py --index sp500
```

DB paths are resolved in this order:

1. `{DJIA,SP500,NASDAQ}_DB_PATH` env var
2. `$DATA_DIR/{djia,sp500,nasdaq}/data.duckdb`
3. `../data/{djia,sp500,nasdaq}/data.duckdb` (relative to the script)

So from a checkout of this repo, no env vars are needed — it just works against the bundled DBs.

## Rebuilding from scratch

The repo ships pre-built DuckDB files in `data/`. You only need `bootstrap.py` if you want to rebuild from the original Stooq CSVs (e.g. extending the start date, adding fields, or auditing). Note that Stooq's free CSV endpoint requires an API key as of mid-2026 — see the script header for usage.

```bash
python3 bootstrap.py --symbol ^spx --name sp500 --start 1928 --output ../data/sp500
python3 bootstrap.py --symbol ^ndq --name nasdaq --start 1970 --output ../data/nasdaq
python3 bootstrap.py --symbol ^dji --name djia --start 1896 --output ../data/djia
```
