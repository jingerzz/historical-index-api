#!/usr/bin/env python3
"""
Daily updater for DJIA, S&P 500, and Nasdaq Composite datasets.

Uses yfinance to fetch the latest trading day data and updates each DuckDB
database, recomputing all technical indicators (SMA 20/50/200, RSI 14,
Bollinger Bands, 52/252-day high/low, drawdown from ATH).

Paths are resolved in this order:
  1. {DJIA,SP500,NASDAQ}_DB_PATH env var
  2. $DATA_DIR/{djia,sp500,nasdaq}/data.duckdb
  3. ../data/{djia,sp500,nasdaq}/data.duckdb (relative to this script)

Usage:
  python3 update_indices.py             # Update all 3 indices
  python3 update_indices.py --index sp500   # Update just S&P 500
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import yfinance as yf


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_DIR = (SCRIPT_DIR.parent / "data").resolve()
DATA_DIR = Path(os.environ.get("DATA_DIR", DEFAULT_DATA_DIR)).resolve()


def db_path_for(name: str) -> Path:
    env_var = f"{name.upper()}_DB_PATH"
    if env_var in os.environ:
        return Path(os.environ[env_var]).resolve()
    return DATA_DIR / name / "data.duckdb"


INDICES = {
    "djia": {
        "symbol": "^DJI",
        "label": "DJIA",
    },
    "sp500": {
        "symbol": "^SPX",
        "label": "S&P 500",
    },
    "nasdaq": {
        # Yahoo doesn't expose Nasdaq Composite cleanly; ^NDX (Nasdaq-100) is
        # the closest stable refresh source. See data/nasdaq/README.md.
        "symbol": "^NDX",
        "label": "Nasdaq Composite",
    },
}


def get_last_date(conn) -> str:
    result = conn.execute("SELECT MAX(date) FROM indicators").fetchone()
    return result[0].isoformat() if result[0] else "1900-01-01"


def fetch_latest(symbol: str, start_date: str):
    ticker = yf.Ticker(symbol)
    df = ticker.history(start=start_date, end=None, auto_adjust=True)
    df = df.reset_index()
    df.columns = [c.lower().replace(" ", "_") for c in df.columns]
    df = df.drop(columns=["dividends", "stock_splits"], errors="ignore")
    if "date" not in df.columns:
        date_col = [c for c in df.columns if "date" in c.lower() or "time" in c.lower()]
        if date_col:
            df = df.rename(columns={date_col[0]: "date"})
    df["date"] = df["date"].dt.strftime("%Y-%m-%d")
    return df


def recompute_indicators(conn) -> None:
    """Drop and rebuild indicators table with all computed columns."""
    conn.execute("""
        CREATE TABLE indicators_new AS
        WITH base AS (
            SELECT date, open, high, low, close, volume,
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
            FROM indicators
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
    """)
    conn.execute("DROP TABLE indicators")
    conn.execute("ALTER TABLE indicators_new RENAME TO indicators")


def update_index(name: str, config: dict) -> str:
    db_path = db_path_for(name)
    if not db_path.exists():
        return f"{config['label']}: FAILED - no DuckDB at {db_path}"

    symbol = config["symbol"]
    label = config["label"]

    conn = duckdb.connect(str(db_path))
    last_date = get_last_date(conn)
    conn.close()
    print(f"  {label}: last date in DB = {last_date}")

    fetch_from = (datetime.strptime(last_date, "%Y-%m-%d") - timedelta(days=5)).strftime("%Y-%m-%d")

    try:
        df = fetch_latest(symbol, fetch_from)
    except Exception as e:
        return f"{label}: FAILED to fetch data - {e}"

    new_rows = df[df["date"] > last_date]
    if new_rows.empty:
        print(f"  {label}: already up to date (no new data since {last_date})")
        return f"{label}: up to date ({last_date})"

    print(f"  {label}: {len(new_rows)} new rows to add: {new_rows['date'].tolist()}")

    conn = duckdb.connect(str(db_path))
    for _, row in new_rows.iterrows():
        conn.execute(
            "INSERT INTO indicators (date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?)",
            [row["date"], row["open"], row["high"], row["low"], row["close"], int(row["volume"])],
        )
    conn.commit()
    recompute_indicators(conn)
    new_last = get_last_date(conn)
    conn.close()

    return f"{label}: {last_date} -> {new_last} (+{len(new_rows)} rows)"


def main() -> int:
    parser = argparse.ArgumentParser(description="Update index datasets with latest data via yfinance")
    parser.add_argument("--index", choices=list(INDICES.keys()), help="Update a specific index (default: all)")
    args = parser.parse_args()

    indices_to_update = {args.index: INDICES[args.index]} if args.index else INDICES

    print(f"\n=== Index Dataset Updater via yfinance ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')}) ===")
    print(f"  DATA_DIR = {DATA_DIR}\n")

    results = []
    any_failed = False
    for name, config in indices_to_update.items():
        try:
            msg = update_index(name, config)
            results.append(msg)
            print(f"  {msg}")
            if "FAILED" in msg:
                any_failed = True
        except Exception as e:
            msg = f"{config['label']}: FAILED - {e}"
            results.append(msg)
            any_failed = True
            print(f"  {msg}")

    print("\n=== Summary ===")
    for r in results:
        print(f"  {r}")
    print()
    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
