# Historical US Index API

Daily OHLCV + computed technical indicators for the three major US equity indices, plus a small Bun/Hono API server and a yfinance-based daily updater.

| Index   | Range                       | Trading days | Source                  |
|---------|-----------------------------|--------------|-------------------------|
| DJIA    | 1896-05-27 → 2026-05-11     | ~33,634      | Stooq (bulk), yfinance (daily refresh) |
| S&P 500 | 1928-01-03 → 2026-05-11     | ~25,789      | Stooq (bulk), yfinance (daily refresh) |
| Nasdaq Composite | 1971-01-04 → 2026-05-11 | ~13,957      | Stooq (bulk), yfinance (daily refresh) |

Each index ships as a single DuckDB file with one `indicators` table — OHLCV plus daily return, SMA(20/50/200), RSI(14), Bollinger Bands, 52-/252-day high/low, and drawdown from all-time high. The DJIA dataset also bundles a small markdown knowledge base on the 1929 crash from public-domain / educational sources.

## Repo layout

```
data/
  djia/    data.duckdb · schema.yaml · knowledge_base/
  sp500/   data.duckdb · schema.yaml
  nasdaq/  data.duckdb · schema.yaml
ingest/    update_indices.py · bootstrap.py · requirements.txt
server/    djia.ts · sp500.ts · nasdaq.ts · server.ts · package.json
automation/  README.md · zo-agent.json · cron-example.sh
```

## Quick start

### Query the data directly (no server)

```bash
duckdb data/djia/data.duckdb -c "SELECT date, close, rsi_14 FROM indicators ORDER BY date DESC LIMIT 5"
```

### Run the API server locally

```bash
cd server
bun install
cp .env.example .env   # then edit INDEX_API_SECRET
bun run server.ts
# -> http://localhost:3000/api/djia?action=help&token=...
```

### Refresh the data with the latest trading day

```bash
cd ingest
pip install -r requirements.txt
DATA_DIR=../data python3 update_indices.py
```

## Endpoints

All three routes share the same action interface. Replace `{index}` with `djia`, `sp500`, or `nasdaq`.

| Action | Params | Description |
|--------|--------|-------------|
| `help` | — | Endpoint metadata + dynamic data range |
| `price` | `date=YYYY-MM-DD` | Full row for one trading day |
| `range` | `start`, `end`, `fields?`, `limit?` | Time series (max 5000 rows) |
| `notable` | — | Worst drops, ATHs, biggest gains |
| `stats` | `start`, `end` | Aggregate stats for a period |
| `search` | `q` (DJIA only) | Search the 1929 crash knowledge base |
| `sources` | — (DJIA only) | List knowledge base citations |

Bearer token auth on every call:

```bash
curl "http://localhost:3000/api/djia?action=price&date=1929-10-29" \
  -H "Authorization: Bearer $INDEX_API_SECRET"
```

## Origin

This was originally built and is still running on [Zo Computer](https://zo.computer) — the Bun/Hono routes power `https://jing.zo.space/api/{djia,sp500,nasdaq}` and the daily refresh runs as a scheduled Zo agent (6:00 AM ET, Mon–Sat). See [`automation/README.md`](automation/README.md) for the agent definition and a portable cron equivalent.

## License

Code: MIT. Data: redistributed from Stooq and Yahoo Finance under fair-use; verify against primary sources before relying on it for trading or research. Knowledge base markdown is excerpted from public-domain and educational sources, each cited inline.
