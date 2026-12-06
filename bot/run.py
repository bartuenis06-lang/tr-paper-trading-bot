"""Daily entry point (GitHub Actions runs this every weekday night).

    python -m bot.run            # writes site/data/state.json
"""
from __future__ import annotations

import datetime as dt
import json
import math

import pandas as pd

from . import backtest as BT, config as C, data as D, model as M, paper as P
from .metrics import stats


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else round(o, 6)
    if hasattr(o, "item"):
        return _clean(o.item())
    return o


def _series(s: pd.Series, every: int = 1):
    s = s.iloc[::every] if every > 1 else s
    return {"dates": [d.strftime("%Y-%m-%d") for d in s.index], "values": [round(float(v), 2) for v in s]}


def build_state(prices, fx, rate, orders, with_backtest=True):
    d0, bot, user, benches, pending_user = P.run(prices, orders)
    last = prices.index[-1]
    cash = prices["TL_CASH"]

    target, diag, info = M.target_weights(prices, last, diagnostics=True)
    names = {k: v[0] for k, v in C.ASSETS.items()}

    def pack(sim, trades=True):
        s = stats(sim.values, cash, sim.trades, fx)
        return {
            "series": _series(sim.values),
            "stats": s,
            "value": float(sim.values.iloc[-1]),
            "weights": sim.weights.iloc[-1].round(4).to_dict(),
            "trades": sim.trades[::-1] if trades else [],
            "pending": sim.pending,
            "drawdown": _series(sim.values / sim.values.cummax() - 1),
        }

    state = {
        "meta": {
            "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "last_close": last.strftime("%Y-%m-%d"),
            "inception_decision": d0.strftime("%Y-%m-%d"),
            "initial_capital": C.INITIAL_CAPITAL,
            "policy_rate_pct": float(rate.iloc[-1]),
            "policy_rate_since": rate.index[-1].strftime("%Y-%m-%d"),
            "usdtry": float(fx.iloc[-1]),
            "assets": names,
            "cost_bps": C.COST_BPS,
            "model": {"trend_lookback": C.TREND_LOOKBACK, "vol_lookback": C.VOL_LOOKBACK,
                      "vol_target": C.VOL_TARGET, "max_weight": C.MAX_WEIGHT,
                      "band": C.REBALANCE_BAND, "decision_freq": C.DECISION_FREQ},
        },
        "fx": _series(fx.loc[d0:]),          # USD/TRY on the same dates as the live series
        "prices": {k: {"last": float(prices[k].iloc[-1]),
                       "chg_1d": float(prices[k].iloc[-1] / prices[k].iloc[-2] - 1)}
                   for k in C.ASSETS},
        "signal": {
            "date": last.strftime("%Y-%m-%d"),
            "target": target.round(4).to_dict(),
            "table": diag.reset_index(names=["asset"]).to_dict("records"),
            "port_vol_unscaled": info["port_vol_unscaled"],
            "scale": info["scale"],
        },
        "bot": pack(bot),
        "user": {**pack(user), "pending_orders": pending_user, "orders": orders},
        "benchmarks": {n: pack(s, trades=False) for n, s in benches.items()},
    }
    if with_backtest:
        hist = prices.loc[:C.HOLDOUT[1]]
        rep, curves = BT.full_report(hist, fx)
        rep["v1_daily"] = BT.v1_daily_report(hist, fx)
        rep["curves"] = {n: _series(v.loc[C.DEV[0]:] / v.loc[C.DEV[0]:].iloc[0] * 100, every=5)
                         for n, v in curves.items()}
        idx = next(iter(curves.values())).loc[C.DEV[0]:].index
        rep["fx_curve"] = _series(fx.reindex(idx), every=5)
        state["backtest"] = rep
    return _clean(state)


def main(with_backtest: bool | None = None):
    prices, fx, rate = D.load_prices_tl()
    orders = P.fetch_orders()
    old = C.SITE_DATA / "state.json"
    if with_backtest is None:   # backtest is slow; recompute weekly (Fridays) or if missing
        prev_bt = json.loads(old.read_text()).get("backtest", {}) if old.exists() else {}
        with_backtest = (not prev_bt) or "fx_curve" not in prev_bt or dt.date.today().weekday() == 4
    state = build_state(prices, fx, rate, orders, with_backtest)
    if not with_backtest and old.exists():
        prev = json.loads(old.read_text())
        if "backtest" in prev:
            state["backtest"] = prev["backtest"]
    C.SITE_DATA.mkdir(parents=True, exist_ok=True)
    old.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")))
    print(f"state.json written: last close {state['meta']['last_close']}, "
          f"bot {state['bot']['value']:.0f} TL, user {state['user']['value']:.0f} TL")


if __name__ == "__main__":
    main()
