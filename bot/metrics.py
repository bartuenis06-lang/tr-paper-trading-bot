from __future__ import annotations

import numpy as np
import pandas as pd


def stats(values: pd.Series, cash: pd.Series, trades=None, fx: pd.Series | None = None) -> dict:
    v = values.dropna()
    r = v.pct_change().dropna()
    c = cash.reindex(v.index).pct_change().dropna()
    years = max((v.index[-1] - v.index[0]).days / 365.25, 1e-9)
    ex = r - c.reindex(r.index)
    dd = v / v.cummax() - 1
    out = {
        "total_return": v.iloc[-1] / v.iloc[0] - 1,
        "cagr": (v.iloc[-1] / v.iloc[0]) ** (1 / years) - 1 if years > 0.5 else None,
        "vol": r.std() * np.sqrt(252) if len(r) > 5 else None,
        "sharpe": ex.mean() / ex.std() * np.sqrt(252) if len(r) > 20 and ex.std() > 0 else None,
        "max_drawdown": dd.min(),
        "current_drawdown": dd.iloc[-1],
    }
    if fx is not None:
        u = v / fx.reindex(v.index)
        out["total_return_usd"] = u.iloc[-1] / u.iloc[0] - 1
        out["cagr_usd"] = (u.iloc[-1] / u.iloc[0]) ** (1 / years) - 1 if years > 0.5 else None
    if trades is not None:
        tr = [x for x in trades if v.index[0] < pd.Timestamp(x["date"]) <= v.index[-1]]
        out["trades_per_year"] = len(tr) / years if years > 0.5 else len(tr)
        out["turnover_per_year"] = sum(x["turnover"] for x in tr) / years if years > 0.5 else None
        out["costs_pct"] = sum(x["cost"] for x in tr) / v.iloc[0]
    return out
