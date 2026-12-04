// Order book for the user's paper portfolio.
//   GET  /api/orders  -> { orders: [...] }              (public, read-only)
//   POST /api/orders  -> { password, weights, note }    (needs TRADE_PASSWORD)
// The password is a Netlify environment variable; it never lives in the repo.
import { getStore } from "@netlify/blobs";
import { timingSafeEqual, randomUUID } from "node:crypto";

const ASSETS = ["TL_CASH", "BIST30", "SP500", "NASDAQ", "GOLD", "UST", "USD"];
const KEY = "all";
const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });

function samePassword(given, expected) {
  const a = Buffer.from(String(given ?? ""));
  const b = Buffer.from(String(expected));
  return a.length === b.length && timingSafeEqual(a, b);
}

function cleanWeights(raw) {
  if (!raw || typeof raw !== "object") return null;
  const out = {};
  let sum = 0;
  for (const [k, v] of Object.entries(raw)) {
    if (!ASSETS.includes(k)) return null;
    const x = Number(v);
    if (!Number.isFinite(x) || x < 0 || x > 100) return null;
    if (x > 0) out[k] = Math.round(x * 100) / 100;
    sum += x;
  }
  return Math.abs(sum - 100) <= 0.5 && Object.keys(out).length ? out : null;
}

export default async (req) => {
  const store = getStore("paper-orders");
  const orders = (await store.get(KEY, { type: "json" })) ?? [];

  if (req.method === "GET") return json({ orders });

  if (req.method !== "POST") return json({ error: "method not allowed" }, 405);

  const expected = Netlify.env.get("TRADE_PASSWORD");
  if (!expected) return json({ error: "TRADE_PASSWORD is not set on Netlify" }, 503);

  let body;
  try {
    body = await req.json();
  } catch {
    return json({ error: "invalid JSON" }, 400);
  }
  if (!samePassword(body.password, expected)) {
    await new Promise((r) => setTimeout(r, 1500)); // slow down guessing
    return json({ error: "wrong password" }, 401);
  }
  const weights = cleanWeights(body.weights);
  if (!weights) return json({ error: "weights must be known assets, >= 0, summing to 100" }, 400);

  const order = {
    id: randomUUID(),
    submitted_at: new Date().toISOString(),
    weights,
    note: String(body.note ?? "").slice(0, 200),
  };
  orders.push(order);
  await store.setJSON(KEY, orders.slice(-500));
  return json({ ok: true, order }, 201);
};

export const config = { path: "/api/orders" };
