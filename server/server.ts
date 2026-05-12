import { Hono } from "hono";
import djia from "./djia";
import sp500 from "./sp500";
import nasdaq from "./nasdaq";

const app = new Hono();

app.get("/", (c) =>
  c.json({
    name: "Historical US Index API",
    indices: ["djia", "sp500", "nasdaq"],
    endpoints: [
      "/api/djia?action=help",
      "/api/sp500?action=help",
      "/api/nasdaq?action=help",
    ],
    auth: "Bearer token via Authorization header or ?token= query param. Set INDEX_API_SECRET env var.",
    repo: "https://github.com/jingerzz/historical-index-api",
  })
);

app.all("/api/djia", (c) => djia(c));
app.all("/api/sp500", (c) => sp500(c));
app.all("/api/nasdaq", (c) => nasdaq(c));

const port = Number(process.env.PORT || 3000);
console.log(`Historical Index API listening on http://localhost:${port}`);

export default { port, fetch: app.fetch };
