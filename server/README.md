# Server

Tiny Bun + Hono server that exposes the three index DuckDB files as a REST API. Each route file (`djia.ts`, `sp500.ts`, `nasdaq.ts`) is a self-contained Hono handler — you can mount them individually under any framework that gives you a `hono` `Context`, or run them all via `server.ts`.

## Prerequisites

- [Bun](https://bun.sh) ≥ 1.0
- [DuckDB CLI](https://duckdb.org/docs/installation/) (the route handlers shell out to `duckdb -json`)

## Setup

```bash
cd server
bun install
cp .env.example .env
# Edit .env and set INDEX_API_SECRET to a long random string
```

## Run

```bash
bun run server.ts
# -> Historical Index API listening on http://localhost:3000
```

Or in watch mode while editing:

```bash
bun run dev
```

## Smoke test

```bash
export TOKEN=$(grep INDEX_API_SECRET .env | cut -d= -f2)

# Metadata + dynamic data range
curl -s "http://localhost:3000/api/djia?action=help&token=$TOKEN" | jq .

# Latest trading day
curl -s "http://localhost:3000/api/sp500?action=range&start=2026-05-01&end=2026-05-11&token=$TOKEN" | jq .

# Famous crashes
curl -s "http://localhost:3000/api/nasdaq?action=notable&token=$TOKEN" | jq '.worst_single_day_drops[:5]'

# 1929 knowledge base (DJIA only)
curl -s "http://localhost:3000/api/djia?action=search&q=Federal+Reserve&token=$TOKEN" | jq .
```

## Action reference

| Action     | Required params       | Optional params              | Notes |
|------------|----------------------|-----------------------------|-------|
| `help`     | —                    | —                           | Returns dynamic `data_range` (min/max date + row count). |
| `price`    | `date`               | —                           | One row, all fields. |
| `range`    | `start`, `end`       | `fields`, `limit` (≤5000)   | `fields=close,rsi_14` returns only those columns + `date`. |
| `notable`  | —                    | —                           | Worst drops, recent ATHs, biggest gains. |
| `stats`    | `start`, `end`       | —                           | Aggregate stats for a period. |
| `search`   | `q`                  | —                           | DJIA only — searches the 1929 knowledge base. |
| `sources`  | —                    | —                           | DJIA only — lists knowledge base citations. |

## Auth notes

- The server requires a bearer token on every request.
- Set `INDEX_API_SECRET` once and all three indices share it, or override per-index with `DJIA_API_SECRET` / `SP500_API_SECRET` / `NASDAQ_API_SECRET`.
- Tokens can be sent as `Authorization: Bearer <token>` or `?token=...`. The query-param fallback exists because some reverse proxies (notably the original zo.space proxy this was deployed on) strip the `Authorization` header.

## Deploying

This is intentionally small enough to drop onto any host that runs Bun:

- **Bun on a VPS / Fly.io / Render**: just `bun run server.ts` behind your usual reverse proxy. Bind `PORT` from the platform.
- **Zo Computer (the original deployment)**: each route file is shaped as a zo.space route handler. Drop `djia.ts` / `sp500.ts` / `nasdaq.ts` into a Zo Space as routes at `/api/djia` etc., and the same code works unchanged. The `server.ts` wrapper is only needed for standalone hosting.
- **Docker / fly.toml**: not included; PRs welcome.

## Security considerations

- The `range` and `search` actions interpolate user input into DuckDB SQL. Input is sanitized with conservative regexes (digits/hyphens for dates, alphanumeric+underscore+comma for field lists, escape single-quotes in search). It's enough for a personal-use API but not a hardened public service — if you expose this to untrusted traffic, swap to parameterized queries via `duckdb-node` or a similar client.
- DuckDB is opened read-only by the API (it only `SELECT`s). Updates happen separately via the `ingest/` scripts.
