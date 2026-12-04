"""Live paper trading: the bot and the user, side by side, from inception.

User orders come from the dashboard (Netlify function). An order is a full
target allocation (percent per asset). It fills at the close of the first
trading day AFTER the Istanbul date it was submitted on - so an order can
never use a price that was already known when it was placed.
"""
from __future__ import annotations

import json
import os
import urllib.request
from zoneinfo import ZoneInfo

import pandas as pd

from . import config as C, engine as E, model as M

IST = ZoneInfo("Europe/Istanbul")


def fetch_orders() -> list[dict]:
    """Public read of the order book; falls back to the last snapshot."""
    url = os.environ.get("SITE_URL", "").rstrip("/")
    if url:
        try:
            with urllib.request.urlopen(f"{url}/api/orders", timeout=20) as r:
                orders = json.load(r).get("orders", [])
            C.ORDERS_CACHE.parent.mkdir(parents=True, exist_ok=True)
            C.ORDERS_CACHE.write_text(json.dumps(orders, indent=1, ensure_ascii=False))
            return orders
        except Exception as e:
            print("could not fetch orders, using snapshot:", e)
    if C.ORDERS_CACHE.exists():
        return json.loads(C.ORDERS_CACHE.read_text())
    return []


def validate(weights: dict) -> pd.Series | None:
    try:
        w = pd.Series({k: float(v) for k, v in weights.items() if k in C.ASSETS})
    except (TypeError, ValueError):
        return None
    if w.empty or (w < 0).any() or abs(w.sum() - 100) > 0.5:
        return None
    return (w / w.sum()).reindex(list(C.ASSETS)).fillna(0.0)


def schedule_user_orders(orders: list[dict], index: pd.DatetimeIndex, inception) -> dict:
    """fill_date -> (target weights, order). Latest order before a fill wins."""
    sched = {}
    for o in sorted(orders, key=lambda o: o["submitted_at"]):
        w = validate(o.get("weights", {}))
        if w is None:
            o["status"] = "rejected"
            continue
        local = pd.Timestamp(o["submitted_at"]).tz_convert(IST)
        day = pd.Timestamp(local.date())
        later = index[(index > day) & (index > pd.Timestamp(inception))]
        fill = later[0] if len(later) else None
        o["fill_date"] = fill.strftime("%Y-%m-%d") if fill is not None else None
        o["status"] = "filled" if fill is not None else "pending"
        if fill is not None:
            sched[fill] = (w, o)
    return sched


def user_decider(sched: dict, index: pd.DatetimeIndex):
    def decide(t, w):
        pos = index.get_loc(t)
        if pos + 1 < len(index) and index[pos + 1] in sched:
            return sched[index[pos + 1]][0]
        return None
    return decide


def run(prices: pd.DataFrame, orders: list[dict]):
    d0 = prices.index[prices.index <= pd.Timestamp(C.INCEPTION_DECISION)][-1]
    bot = E.simulate(prices, d0, None, E.band_decider(M.target_weights, prices, C.REBALANCE_BAND))
    sched = schedule_user_orders(orders, prices.index, d0)
    user = E.simulate(prices, d0, None, user_decider(sched, prices.index))
    pending_user = [o for o in orders if o.get("status") == "pending"]
    benches = {}
    for name, key in C.BENCHMARKS.items():
        w = pd.Series({key: 1.0})
        benches[name] = E.simulate(prices, d0, None, lambda t, cur, w=w, s={"f": 1}:
                                   (s.update(f=0) or w) if s["f"] else None)
    return d0, bot, user, benches, pending_user
