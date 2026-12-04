"""Historical test of the bot.

Protocol (to avoid fooling ourselves):
* The model's parameters are fixed in config.py before any test.
* ONE parameter (the rebalancing band) is chosen on the development period
  2015-2020 only.
* 2021-2025 (holdout) is evaluated once with that choice.
"""
from __future__ import annotations

import pandas as pd

from . import config as C, engine as E, model as M
from .metrics import stats


def _prev_day(prices, date):
    return prices.index[prices.index < pd.Timestamp(date)][-1]


def run_bot(prices, start, end, band, freq=None):
    d0 = _prev_day(prices, start)
    return E.simulate(prices, d0, end, E.band_decider(M.target_weights, prices, band, freq))


def run_benchmarks(prices, start, end):
    d0 = _prev_day(prices, start)
    out = {}
    for name, key in C.BENCHMARKS.items():
        w = pd.Series({key: 1.0})
        out[name] = E.simulate(prices, d0, end, E.periodic_decider(w, "YE"))
    ew = pd.Series(1 / len(C.RISKY), index=C.RISKY)
    out["Eşit ağırlık (6 varlık)"] = E.simulate(prices, d0, end, E.periodic_decider(ew, "QE"))
    return out


def choose_band(prices):
    rows = []
    for b in C.BAND_GRID:
        res = run_bot(prices, *C.DEV, band=b)
        s = stats(res.values.loc[C.DEV[0]:], prices["TL_CASH"], res.trades)
        rows.append({"band": b, **s})
    table = pd.DataFrame(rows).set_index("band")
    return float(table["sharpe"].idxmax()), table


def v1_daily_report(prices, fx):
    """The first design (daily decisions), kept for transparency."""
    out = {}
    for pname, (s, e) in {"dev": C.DEV, "holdout": C.HOLDOUT}.items():
        r = run_bot(prices, s, e, 0.025, freq="D")
        out[pname] = stats(r.values.loc[s:], prices["TL_CASH"], r.trades, fx)
    return out


def full_report(prices, fx):
    band, grid = choose_band(prices)
    periods = {"dev": C.DEV, "holdout": C.HOLDOUT, "full": (C.DEV[0], C.HOLDOUT[1])}
    report = {"chosen_band": band, "band_grid": grid.reset_index().to_dict("records"),
              "periods": {}}
    curves = {}
    for pname, (s, e) in periods.items():
        sims = {"Bot": run_bot(prices, s, e, band), **run_benchmarks(prices, s, e)}
        report["periods"][pname] = {
            n: stats(r.values.loc[s:], prices["TL_CASH"], r.trades, fx) for n, r in sims.items()}
        if pname == "full":
            curves = {n: r.values for n, r in sims.items()}
            report["avg_weights_full"] = sims["Bot"].weights.loc[s:].mean().round(4).to_dict()
    return report, curves
