# S&P 500 Historical Dataset

Daily S&P 500 prices from **1928-01-03 → present** with computed technical indicators.

## Source

- **Bulk historical price data** (1928 → 2026-04-30): Stooq.com, symbol `^SPX`
- **Daily refresh** (2026-05-01 → present): yfinance, symbol `^SPX`

## Tables

### `indicators`

~25,800 rows of daily OHLCV plus computed:

- Daily change, daily return %
- SMA 20 / 50 / 200
- RSI(14)
- Bollinger Bands (20-day, ±2σ)
- 52-day and 252-day high/low
- Drawdown from all-time high

## Example queries

```sql
-- Black Monday 1987
SELECT date, close, daily_return_pct, rsi_14, drawdown_from_ath_pct
FROM indicators WHERE date = '1987-10-19';

-- COVID crash week
SELECT date, close, daily_return_pct, sma_20
FROM indicators WHERE date BETWEEN '2020-03-09' AND '2020-03-23'
ORDER BY date;

-- Worst single days in history
SELECT date, close, daily_return_pct
FROM indicators ORDER BY daily_return_pct LIMIT 10;
```
