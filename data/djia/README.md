# DJIA Historical Dataset

Daily Dow Jones Industrial Average prices from **1896-05-27 → present** with computed technical indicators, plus a small knowledge base about the 1929 crash.

## Source

- **Bulk historical price data** (1896 → 2026-04-30): Stooq.com, symbol `^DJI`
- **Daily refresh** (2026-05-01 → present): yfinance, symbol `^DJI`
- **Knowledge base**: 8 public-domain / educational sources on the 1929 crash and Great Depression

The switch from Stooq to yfinance for the daily refresh happened in early May 2026 after Stooq's free CSV endpoint started requiring an API key.

## Tables

### `indicators`

~33,600 rows of daily OHLCV plus computed:

- Daily change, daily return %
- SMA 20 / 50 / 200
- RSI(14)
- Bollinger Bands (20-day, ±2σ)
- 52-day and 252-day high/low
- Drawdown from all-time high

### `knowledge_base`

19 text chunks from 8 sources covering the 1929 crash and Great Depression. Each row carries `source_id`, `title`, `publisher`, `author`, `url`, `type`, and a `content` body chunked for retrieval. **Cite the original source URL** when quoting.

## Example queries

```sql
-- Black Tuesday
SELECT date, close, daily_return_pct, rsi_14, drawdown_from_ath_pct
FROM indicators WHERE date = '1929-10-29';

-- Crash week with indicators
SELECT date, close, daily_return_pct, rsi_14, sma_20
FROM indicators WHERE date BETWEEN '1929-10-24' AND '1929-10-30'
ORDER BY date;

-- Worst single days in history
SELECT date, close, daily_return_pct
FROM indicators ORDER BY daily_return_pct LIMIT 10;

-- Search the knowledge base
SELECT source_id, title, publisher, url, substring(content, 1, 500)
FROM knowledge_base WHERE content ILIKE '%Federal Reserve%';
```

## Knowledge base sources

| Source                              | Publisher                       | Type                |
|-------------------------------------|---------------------------------|---------------------|
| Federal Reserve History             | Federal Reserve                 | Primary analysis    |
| 1929 Timeline                       | Historic Newspapers             | Timeline            |
| Great Depression Overview           | Library of Congress             | Primary source      |
| Wall Street Crash of 1929           | Wikipedia                       | Encyclopedia        |
| The Crash of 1929                   | Bill of Rights Institute        | Educational         |
| Black Tuesday                       | History.com                     | Historical narrative |
| Stock Market Crash of 1929          | Lumen Learning                  | Educational         |
| Records of Resilience               | US House of Representatives     | Government primary  |
