import type { Context } from "hono";
import { timingSafeEqual } from "node:crypto";
import path from "node:path";

const DB_PATH =
  process.env.DJIA_DB_PATH ||
  path.join(process.env.DATA_DIR || path.resolve(import.meta.dir, "../data"), "djia", "data.duckdb");

const API_SECRET = process.env.DJIA_API_SECRET || process.env.INDEX_API_SECRET || "";

function constantTimeEqual(a: string, b: string): boolean {
  const aBytes = Buffer.from(a);
  const bBytes = Buffer.from(b);
  if (aBytes.length !== bBytes.length) return false;
  return timingSafeEqual(aBytes, bBytes);
}

function requireAuth(c: Context): boolean {
  if (!API_SECRET) return false;
  const auth = c.req.header("authorization");
  let token = "";
  if (auth?.startsWith("Bearer ")) {
    token = auth.slice(7);
  } else {
    const url = new URL(c.req.url);
    token = url.searchParams.get("token") || "";
  }
  if (!token) return false;
  return constantTimeEqual(token, API_SECRET);
}

async function queryDuckDB(sql: string): Promise<any[]> {
  const proc = Bun.spawn(
    ["duckdb", DB_PATH, "-json", "-c", sql],
    { stdout: "pipe", stderr: "pipe" }
  );
  const stdout = await new Response(proc.stdout).text();
  const stderr = await new Response(proc.stderr).text();
  await proc.exited;
  if (proc.exitCode !== 0) throw new Error(stderr);
  try {
    return JSON.parse(stdout || "[]");
  } catch {
    return [];
  }
}

export default async (c: Context) => {
  if (!requireAuth(c)) {
    return c.json({ error: "Unauthorized. Provide Authorization: Bearer <token> header or ?token= query param" }, 401);
  }

  const url = new URL(c.req.url);
  const action = url.searchParams.get("action") || "help";

  try {
    switch (action) {
      case "help": {
        const meta = await queryDuckDB(
          "SELECT MIN(date)::VARCHAR AS first_date, MAX(date)::VARCHAR AS last_date, COUNT(*) AS trading_days FROM indicators"
        );
        return c.json({
          name: "DJIA Historical API",
          description: "Daily DJIA prices with technical indicators and a 1929 crash knowledge base",
          version: "1.0.0",
          data_range: meta[0],
          source: "Stooq.com (^DJI) bulk history + yfinance (^DJI) daily refresh",
          endpoints: {
            "?action=price&date=YYYY-MM-DD": "Get price and indicators for a specific date",
            "?action=range&start=YYYY-MM-DD&end=YYYY-MM-DD&fields=close,rsi_14": "Get data for a date range (optional fields filter)",
            "?action=notable": "Get notable dates (crashes, highs, lows)",
            "?action=search&q=keyword": "Search the 1929 crash knowledge base",
            "?action=stats&start=YYYY-MM-DD&end=YYYY-MM-DD": "Get summary statistics for a period",
            "?action=sources": "List all knowledge base sources with citations",
          },
        });
      }

      case "price": {
        const date = url.searchParams.get("date");
        if (!date) return c.json({ error: "date parameter required (YYYY-MM-DD)" }, 400);
        const safeDate = date.replace(/[^0-9-]/g, "");
        const rows = await queryDuckDB(
          `SELECT * FROM indicators WHERE date = '${safeDate}' LIMIT 1`
        );
        if (rows.length === 0) return c.json({ error: "No data for this date (market may have been closed)" }, 404);
        return c.json({ data: rows[0], source: "Stooq/DJIA historical data" });
      }

      case "range": {
        const start = url.searchParams.get("start");
        const end = url.searchParams.get("end");
        if (!start || !end) return c.json({ error: "start and end parameters required (YYYY-MM-DD)" }, 400);

        const fieldsParam = url.searchParams.get("fields");
        const fields = fieldsParam ? `date, ${fieldsParam.replace(/[^a-z0-9_,]/gi, "")}` : "*";
        const limit = parseInt(url.searchParams.get("limit") || "500");

        const safeStart = start.replace(/[^0-9-]/g, "");
        const safeEnd = end.replace(/[^0-9-]/g, "");
        const rows = await queryDuckDB(
          `SELECT ${fields} FROM indicators WHERE date BETWEEN '${safeStart}' AND '${safeEnd}' ORDER BY date LIMIT ${Math.min(limit, 5000)}`
        );
        return c.json({ count: rows.length, data: rows, source: "Stooq/DJIA historical data" });
      }

      case "notable": {
        const [crashes, highs, biggest_gains] = await Promise.all([
          queryDuckDB(`SELECT date, close, daily_return_pct, rsi_14, drawdown_from_ath_pct FROM indicators WHERE daily_return_pct < -5 ORDER BY daily_return_pct LIMIT 20`),
          queryDuckDB(`SELECT date, close, daily_return_pct, drawdown_from_ath_pct FROM indicators WHERE drawdown_from_ath_pct = 0 ORDER BY date DESC LIMIT 20`),
          queryDuckDB(`SELECT date, close, daily_return_pct, rsi_14 FROM indicators WHERE daily_return_pct > 5 ORDER BY daily_return_pct DESC LIMIT 20`),
        ]);
        return c.json({
          worst_single_day_drops: crashes,
          all_time_highs_recent: highs,
          biggest_single_day_gains: biggest_gains,
          source: "Stooq/DJIA historical data",
        });
      }

      case "stats": {
        const start = url.searchParams.get("start");
        const end = url.searchParams.get("end");
        if (!start || !end) return c.json({ error: "start and end parameters required" }, 400);

        const safeStart = start.replace(/[^0-9-]/g, "");
        const safeEnd = end.replace(/[^0-9-]/g, "");
        const rows = await queryDuckDB(`
          SELECT
            count(*) as trading_days,
            FIRST(close ORDER BY date) as start_price,
            LAST(close ORDER BY date) as end_price,
            ROUND((LAST(close ORDER BY date) - FIRST(close ORDER BY date)) / FIRST(close ORDER BY date) * 100, 2) as total_return_pct,
            ROUND(MAX(close), 2) as period_high,
            ROUND(MIN(close), 2) as period_low,
            ROUND(AVG(daily_return_pct), 4) as avg_daily_return_pct,
            ROUND(STDDEV(daily_return_pct), 4) as daily_volatility_pct,
            ROUND(MIN(daily_return_pct), 2) as worst_day_pct,
            ROUND(MAX(daily_return_pct), 2) as best_day_pct,
            MIN(date) as actual_start,
            MAX(date) as actual_end
          FROM indicators
          WHERE date BETWEEN '${safeStart}' AND '${safeEnd}'
        `);
        return c.json({ stats: rows[0], source: "Stooq/DJIA historical data" });
      }

      case "search": {
        const q = url.searchParams.get("q");
        if (!q) return c.json({ error: "q parameter required" }, 400);

        const safeQ = q.replace(/'/g, "''").substring(0, 200);
        const rows = await queryDuckDB(`
          SELECT source_id, title, publisher, author, url, type,
                 CASE WHEN length(content) > 800 THEN substring(content, 1, 800) || '...' ELSE content END as excerpt
          FROM knowledge_base
          WHERE content ILIKE '%${safeQ}%'
          ORDER BY source_id, chunk_index
          LIMIT 10
        `);
        return c.json({
          query: q,
          results: rows.length,
          data: rows,
          citation_note: "All results include source URL for citation. Please cite the original publisher when using this information.",
        });
      }

      case "sources": {
        const rows = await queryDuckDB(`
          SELECT DISTINCT source_id, title, publisher, author, url, type
          FROM knowledge_base
          ORDER BY source_id
        `);
        return c.json({
          sources: rows,
          citation_note: "When citing information from this API, please reference the original source URL and publisher.",
        });
      }

      default:
        return c.json({ error: `Unknown action: ${action}. Use ?action=help for documentation.` }, 400);
    }
  } catch (err: any) {
    return c.json({ error: "Query failed", details: err.message }, 500);
  }
};
