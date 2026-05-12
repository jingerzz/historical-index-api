#!/usr/bin/env python3
"""
Reusable ingest pipeline for historical index data from Stooq.
Downloads OHLCV data in chunks, computes technical indicators, and builds a DuckDB database.

Usage:
  python bootstrap.py --symbol ^spx --name sp500 --start 1928 --output ../data/sp500
  python bootstrap.py --symbol ^ndq --name nasdaq --start 1970 --output ../data/nasdaq
  python bootstrap.py --symbol ^dji --name djia --start 1896 --output ../data/djia
"""

import argparse
import csv
import io
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, date
from pathlib import Path


STANDARD_FIELDS = ["Date", "Open", "High", "Low", "Close", "Volume"]


def download_stooq_chunk(symbol: str, d1: str, d2: str) -> str:
    """Download a CSV chunk from Stooq. Returns CSV text."""
    url = f"https://stooq.com/q/d/l/?s={symbol}&d1={d1}&d2={d2}&i=d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def normalize_row(row: dict) -> dict:
    """Normalize a Stooq CSV row to standard OHLCV fields."""
    return {
        "Date": row.get("Date", "").strip(),
        "Open": row.get("Open", row.get("Close", "0")),
        "High": row.get("High", row.get("Close", "0")),
        "Low": row.get("Low", row.get("Close", "0")),
        "Close": row.get("Close", "0"),
        "Volume": row.get("Volume", "0"),
    }


def download_full_history(symbol: str, start_year: int, end_year: int = None) -> list[dict]:
    """Download full history in decade-sized chunks, dedup by date."""
    if end_year is None:
        end_year = datetime.now().year

    all_rows = {}
    # Build chunks: decade-sized windows with 1-year overlap
    chunks = []
    y = start_year
    while y <= end_year:
        chunk_end = min(y + 9, end_year)
        chunks.append((f"{y}0101", f"{chunk_end}1231"))
        y += 10

    for i, (d1, d2) in enumerate(chunks):
        print(f"  Downloading chunk {i+1}/{len(chunks)}: {d1} - {d2} ...", flush=True)
        try:
            csv_text = download_stooq_chunk(symbol, d1, d2)
            reader = csv.DictReader(io.StringIO(csv_text))
            count = 0
            for row in reader:
                normalized = normalize_row(row)
                dt = normalized["Date"]
                if dt and dt not in all_rows:
                    all_rows[dt] = normalized
                    count += 1
            print(f"    Got {count} new rows", flush=True)
        except Exception as e:
            print(f"    Error: {e}", flush=True)
        time.sleep(1)  # be nice to Stooq

    # Sort by date
    sorted_rows = sorted(all_rows.values(), key=lambda r: r["Date"])
    print(f"  Total unique rows: {len(sorted_rows)}", flush=True)
    return sorted_rows


def write_csv(rows: list[dict], path: Path):
    """Write rows to CSV."""
    if not rows:
        raise ValueError("No data to write")
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=STANDARD_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"  Wrote {len(rows)} rows to {path}", flush=True)


def build_duckdb(csv_path: Path, db_path: Path, index_name: str):
    """Load CSV into DuckDB and compute all technical indicators."""
    if db_path.exists():
        db_path.unlink()

    sql = f"""
-- Load raw data
CREATE TABLE raw AS
SELECT
    CAST("Date" AS DATE) as date,
    CAST("Open" AS DOUBLE) as open,
    CAST("High" AS DOUBLE) as high,
    CAST("Low" AS DOUBLE) as low,
    CAST("Close" AS DOUBLE) as close,
    CAST("Volume" AS BIGINT) as volume
FROM read_csv_auto('{csv_path}')
ORDER BY date;

-- Compute indicators
CREATE TABLE indicators AS
WITH base AS (
    SELECT *,
        close - LAG(close) OVER (ORDER BY date) as daily_change,
        ROUND((close - LAG(close) OVER (ORDER BY date)) / NULLIF(LAG(close) OVER (ORDER BY date), 0) * 100, 4) as daily_return_pct,
        AVG(close) OVER (ORDER BY date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) as sma_20,
        AVG(close) OVER (ORDER BY date ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) as sma_50,
        AVG(close) OVER (ORDER BY date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW) as sma_200,
        STDDEV(close) OVER (ORDER BY date ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) as std_20,
        MAX(close) OVER (ORDER BY date ROWS BETWEEN 51 PRECEDING AND CURRENT ROW) as high_52d,
        MIN(close) OVER (ORDER BY date ROWS BETWEEN 51 PRECEDING AND CURRENT ROW) as low_52d,
        MAX(close) OVER (ORDER BY date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW) as high_252d,
        MIN(close) OVER (ORDER BY date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW) as low_252d,
        MAX(close) OVER (ORDER BY date ROWS UNBOUNDED PRECEDING) as ath
    FROM raw
),
rsi_prep AS (
    SELECT *,
        CASE WHEN daily_change > 0 THEN daily_change ELSE 0 END as gain,
        CASE WHEN daily_change < 0 THEN ABS(daily_change) ELSE 0 END as loss
    FROM base
),
rsi_avg AS (
    SELECT *,
        AVG(gain) OVER (ORDER BY date ROWS BETWEEN 13 PRECEDING AND CURRENT ROW) as avg_gain_14,
        AVG(loss) OVER (ORDER BY date ROWS BETWEEN 13 PRECEDING AND CURRENT ROW) as avg_loss_14
    FROM rsi_prep
)
SELECT
    date, open, high, low, close, volume,
    ROUND(daily_change, 2) as daily_change,
    daily_return_pct,
    ROUND(sma_20, 2) as sma_20,
    ROUND(sma_50, 2) as sma_50,
    ROUND(sma_200, 2) as sma_200,
    ROUND(CASE WHEN avg_loss_14 = 0 THEN 100
               ELSE 100 - (100 / (1 + avg_gain_14 / avg_loss_14))
          END, 2) as rsi_14,
    ROUND(sma_20 + 2 * std_20, 2) as bb_upper,
    ROUND(sma_20 - 2 * std_20, 2) as bb_lower,
    ROUND(high_52d, 2) as high_52d,
    ROUND(low_52d, 2) as low_52d,
    ROUND(high_252d, 2) as high_252d,
    ROUND(low_252d, 2) as low_252d,
    ROUND((close - ath) / ath * 100, 2) as drawdown_from_ath_pct
FROM rsi_avg
ORDER BY date;

-- Verify
SELECT count(*) as total_rows,
       min(date) as first_date,
       max(date) as last_date
FROM indicators;

DROP TABLE raw;
"""
    result = subprocess.run(
        ["duckdb", str(db_path), "-c", sql],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"  DuckDB ERROR: {result.stderr}", flush=True)
        sys.exit(1)
    print(f"  DuckDB built: {result.stdout.strip()}", flush=True)


def verify_db(db_path: Path):
    """Print verification stats."""
    queries = [
        "SELECT count(*) as rows, min(date) as first, max(date) as last FROM indicators",
        "SELECT date, close, daily_return_pct, rsi_14, drawdown_from_ath_pct FROM indicators ORDER BY daily_return_pct LIMIT 5",
        "SELECT date, close, daily_return_pct FROM indicators ORDER BY daily_return_pct DESC LIMIT 5",
    ]
    for q in queries:
        result = subprocess.run(
            ["duckdb", str(db_path), "-c", q],
            capture_output=True, text=True
        )
        print(f"  {result.stdout.strip()}", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Ingest historical index data from Stooq")
    parser.add_argument("--symbol", required=True, help="Stooq symbol (e.g. ^spx, ^ndq, ^dji)")
    parser.add_argument("--name", required=True, help="Short name for the index (e.g. sp500, nasdaq, djia)")
    parser.add_argument("--start", type=int, required=True, help="Start year for data download")
    parser.add_argument("--end", type=int, default=None, help="End year (default: current year)")
    parser.add_argument("--output", required=True, help="Output directory for the dataset")
    args = parser.parse_args()

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    source_dir = output / "source"
    source_dir.mkdir(exist_ok=True)

    csv_path = source_dir / f"{args.name}_daily.csv"

    # Step 1: Download
    print(f"\n=== Downloading {args.name.upper()} ({args.symbol}) from {args.start} ===", flush=True)
    rows = download_full_history(args.symbol, args.start, args.end)
    write_csv(rows, csv_path)

    # Step 2: Build DuckDB
    db_path = output / "data.duckdb"
    print(f"\n=== Building DuckDB with indicators ===", flush=True)
    build_duckdb(csv_path, db_path, args.name)

    # Step 3: Verify
    print(f"\n=== Verification ===", flush=True)
    verify_db(db_path)

    print(f"\n=== Done: {output} ===", flush=True)


if __name__ == "__main__":
    main()
