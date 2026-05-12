# Nasdaq Composite Historical Dataset

Daily Nasdaq Composite prices from **1971-01-04 → present** with computed technical indicators.

## Source

- **Bulk historical price data** (1971 → 2026-04-30): Stooq.com, symbol `^NDQ`
- **Daily refresh** (2026-05-01 → present): yfinance, symbol `^NDX`

> Note: the bulk Stooq pull uses the Nasdaq Composite (`^NDQ`); the yfinance daily refresh tracks Nasdaq-100 (`^NDX`) because Yahoo doesn't expose a stable Composite series. Late 2026-05 onward, the daily prices reflect Nasdaq-100. For most regime/technical-indicator purposes this is fine — the two move together within ~10–20 bps daily — but be aware if you're computing long-horizon Composite-specific stats.

## Tables

### `indicators`

~13,900 rows of daily OHLCV plus computed:

- Daily change, daily return %
- SMA 20 / 50 / 200
- RSI(14)
- Bollinger Bands (20-day, ±2σ)
- 52-day and 252-day high/low
- Drawdown from all-time high

## Example queries

```sql
-- Dot-com peak
SELECT date, close, daily_return_pct, rsi_14, drawdown_from_ath_pct
FROM indicators WHERE date = '2000-03-10';

-- Largest drawdown from ATH
SELECT date, close, drawdown_from_ath_pct
FROM indicators ORDER BY drawdown_from_ath_pct LIMIT 10;

-- Recent state
SELECT date, close, rsi_14, drawdown_from_ath_pct
FROM indicators ORDER BY date DESC LIMIT 5;
```
