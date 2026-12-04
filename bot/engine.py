"""Portfolio simulator shared by the backtest, the bot and the user's game.

Timeline for every day t (close to close):
  1. Positions earn day-t returns; weights drift with prices.
  2. If an order was scheduled for t, trade to its target at t's close,
     paying COST_BPS on the traded value of each asset.
  3. At t's close, `decide(t, weights)` may return a new target, which is
     filled at the NEXT trading day's close (no same-close execution).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import config as C


@dataclass
class SimResult:
    values: pd.Series
    weights: pd.DataFrame
    trades: list = field(default_factory=list)
    pending: dict | None = None        # decided on the last day, fills next day


def simulate(prices: pd.DataFrame, start, end=None, decide=None,
             initial: float = C.INITIAL_CAPITAL, cost_bps=None,
             start_weights: pd.Series | None = None) -> SimResult:
    cost_bps = cost_bps or C.COST_BPS
    bps = pd.Series(cost_bps).reindex(prices.columns).fillna(0).values / 1e4
    px = prices.loc[start:end] if end else prices.loc[start:]
    rets = px.pct_change().fillna(0.0).values
    dates = px.index
    cols = list(px.columns)

    w = (start_weights.reindex(cols).fillna(0).values if start_weights is not None
         else np.array([1.0 if c == "TL_CASH" else 0.0 for c in cols]))
    value = initial
    values, wh, trades = [], [], []
    scheduled = None
    if decide is not None:
        tgt = decide(dates[0], pd.Series(w, index=cols))
        if tgt is not None:
            scheduled = tgt.reindex(cols).fillna(0).values

    values.append(value); wh.append(w.copy())
    for i in range(1, len(dates)):
        t = dates[i]
        r = rets[i]
        gross = 1 + float(w @ r)
        value *= gross
        w = w * (1 + r) / gross
        if scheduled is not None:
            dw = scheduled - w
            cost = float(np.abs(dw) @ bps) * value
            trades.append({
                "date": t.strftime("%Y-%m-%d"),
                "value_before": value,
                "cost": cost,
                "turnover": float(np.abs(dw).sum()) / 2,
                "changes": {c: round(float(d), 4) for c, d in zip(cols, dw) if abs(d) > 1e-4},
                "target": {c: round(float(x), 4) for c, x in zip(cols, scheduled) if x > 1e-4},
            })
            value -= cost
            w = scheduled.copy()
            scheduled = None
        if decide is not None:
            tgt = decide(t, pd.Series(w, index=cols))
            if tgt is not None:
                scheduled = tgt.reindex(cols).fillna(0).values
        values.append(value); wh.append(w.copy())

    pending = None
    if scheduled is not None:
        pending = {c: round(float(x), 4) for c, x in zip(cols, scheduled) if x > 1e-4}
    return SimResult(pd.Series(values, index=dates), pd.DataFrame(wh, index=dates, columns=cols),
                     trades, pending)


def is_last_day_of_period(prices_index: pd.DatetimeIndex, t, freq: str | None) -> bool:
    if not freq or freq == "D":
        return True
    pos = prices_index.get_loc(t)
    if pos == len(prices_index) - 1:          # today: decide if the period ends today
        nxt = t + pd.offsets.BDay(1)
    else:
        nxt = prices_index[pos + 1]
    return pd.Period(t, freq) != pd.Period(nxt, freq)


def band_decider(model_fn, prices, band: float, freq: str | None = None):
    """Bot rule: at each decision date (weekly by default), trade to the model
    target only if some weight has drifted more than `band` away from it
    ((s,S)-style policy with S = target). The first decision always trades."""
    freq = C.DECISION_FREQ if freq is None else freq
    state = {"first": True}

    def decide(t, w):
        if not state["first"] and not is_last_day_of_period(prices.index, t, freq):
            return None
        state["first"] = False
        target = model_fn(prices, t)
        if band <= 0 or (target - w.reindex(target.index).fillna(0)).abs().max() > band:
            return target
        return None
    return decide


def periodic_decider(target: pd.Series, freq: str = "QE"):
    """Fixed-weight benchmark rebalanced at period ends (and at the start)."""
    state = {"started": False}
    def decide(t, w):
        nxt = t + pd.offsets.BDay(1)
        is_period_end = pd.Period(t, freq.replace("E", "")) != pd.Period(nxt, freq.replace("E", ""))
        if not state["started"] or is_period_end:
            state["started"] = True
            return target
        return None
    return decide
