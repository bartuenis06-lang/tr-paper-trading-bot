"""The bot's allocation rule. Uses ONLY prices up to and including date t.

1. Trend filter : a risky asset is eligible if it beat TL cash over ~1 year.
2. Risk budget  : eligible assets get weights proportional to 1/volatility,
                  capped at MAX_WEIGHT per asset.
3. Vol target   : scale the risky sleeve so expected portfolio volatility is
                  at most VOL_TARGET; the rest stays in TL cash.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf

from . import config as C

warnings.filterwarnings("ignore", category=RuntimeWarning)


def _cap_and_redistribute(w: pd.Series, cap: float) -> pd.Series:
    """Water-filling: cap weights, hand the excess to uncapped names pro rata.
    If everything hits the cap, the remainder is left unallocated (-> cash)."""
    w = w.copy()
    for _ in range(len(w)):
        over = w > cap + 1e-12
        if not over.any():
            break
        excess = (w[over] - cap).sum()
        w[over] = cap
        free = ~over & (w < cap)
        if not free.any():
            break
        w[free] += excess * w[free] / w[free].sum()
    return w.clip(upper=cap)


def target_weights(prices: pd.DataFrame, t, diagnostics: bool = False):
    hist = prices.loc[:t]
    need = max(C.TREND_LOOKBACK, C.VOL_LOOKBACK) + 1
    if len(hist) < need:
        raise ValueError(f"{t}: need {need} rows of history, have {len(hist)}")

    look = hist.iloc[-(C.TREND_LOOKBACK + 1):]
    growth = look.iloc[-1] / look.iloc[0]
    cash_growth = growth["TL_CASH"]
    rets = hist[C.RISKY].pct_change().iloc[-C.VOL_LOOKBACK:]
    vol = rets.std() * np.sqrt(252)

    eligible = [a for a in C.RISKY if growth[a] > cash_growth and vol[a] > 0]
    w = pd.Series(0.0, index=list(C.ASSETS))
    port_vol, scale = 0.0, 0.0
    if eligible:
        inv = 1 / vol[eligible]
        risky = _cap_and_redistribute(inv / inv.sum(), C.MAX_WEIGHT)
        cov = LedoitWolf().fit(rets[eligible].values).covariance_ * 252
        port_vol = float(np.sqrt(risky.values @ cov @ risky.values))
        scale = min(1.0, C.VOL_TARGET / port_vol) if port_vol > 0 else 1.0
        w[eligible] = risky * scale
    w["TL_CASH"] = 1 - w[C.RISKY].sum()
    w = w.clip(lower=0)
    w = w / w.sum()

    if not diagnostics:
        return w
    diag = pd.DataFrame({
        "trend_1y": growth[C.RISKY] - 1,
        "cash_1y": cash_growth - 1,
        "vol_3m": vol,
        "eligible": [a in eligible for a in C.RISKY],
        "target": w[C.RISKY],
    })
    return w, diag, {"port_vol_unscaled": port_vol, "scale": scale}
