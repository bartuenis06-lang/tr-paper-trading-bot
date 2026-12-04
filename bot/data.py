"""Prices in TRY on one calendar + the CBRT policy rate."""
from __future__ import annotations

import datetime as dt
import time

import numpy as np
import pandas as pd

from . import config as C


def _download(tickers, start, end=None, tries=3):
    import yfinance as yf
    for i in range(tries):
        try:
            d = yf.download(tickers, start=start, end=end, auto_adjust=False,
                            progress=False, group_by="column", threads=False)
            px = d["Adj Close"]
            if not px.empty and px.notna().any().all():
                return px
        except Exception as e:  # network hiccups
            print("download error:", e)
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"could not download {tickers}")


def drop_unfinished_today(px: pd.DataFrame, now_utc: dt.datetime | None = None) -> pd.DataFrame:
    """Yahoo returns *intraday* prices for today. Never use them as a close."""
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    if now_utc.hour < C.US_CLOSE_UTC_HOUR:
        px = px[px.index.date < now_utc.date()]
    return px


def load_policy_rate(scrape: bool = True) -> pd.Series:
    """Decision table (effective_date -> % rate). Tries tcmb.gov.tr first,
    falls back to / merges with the committed CSV."""
    csv = pd.read_csv(C.POLICY_RATE_CSV, comment="#", parse_dates=["effective_date"])
    s = csv.set_index("effective_date")["rate_pct"]
    if scrape:
        try:
            tables = pd.read_html(C.TCMB_URL, decimal=".", thousands=None)
            t = next(t for t in tables if t.shape[1] >= 3)
            t.columns = ["date", "borrow", "lend"]
            t["date"] = pd.to_datetime(t["date"], format="%d.%m.%Y", errors="coerce")
            t["lend"] = pd.to_numeric(t["lend"], errors="coerce")
            live = t.dropna(subset=["date", "lend"]).set_index("date")["lend"]
            if len(live) > 20:
                s = live.combine_first(s)
        except Exception as e:
            print("TCMB scrape failed, using CSV:", e)
    return s.sort_index()


def tl_cash_index(calendar: pd.DatetimeIndex, rate: pd.Series) -> pd.Series:
    """Value of 1 TRY deposited at the policy rate, accrued by calendar days."""
    r = rate.reindex(rate.index.union(calendar)).ffill().reindex(calendar) / 100
    days = calendar.to_series().diff().dt.days.fillna(0).values
    growth = (1 + r.shift(1).fillna(r.iloc[0]).values) ** (days / 365.0)
    return pd.Series(np.cumprod(growth), index=calendar, name="TL_CASH")


def load_prices_tl(start=C.DATA_START, end=None, now_utc=None, scrape_rate=True):
    """Daily TRY value index of every asset, on a weekday calendar.
    Returns (prices_tl, usdtry, policy_rate_series)."""
    tickers = {k: v[1] for k, v in C.ASSETS.items() if v[1]}
    raw = _download(list(tickers.values()) + [C.FX_TICKER], start, end)
    raw = drop_unfinished_today(raw, now_utc)
    cal = raw.index[raw.notna().any(axis=1) & (raw.index.dayofweek < 5)]
    raw = raw.reindex(cal).ffill(limit=5)          # holidays on one market: flat
    fx = raw[C.FX_TICKER]
    px = pd.DataFrame(index=cal)
    for k, (_, tic, cur) in C.ASSETS.items():
        if tic:
            px[k] = raw[tic] * (fx if cur == "USD" else 1.0)
    px["USD"] = fx
    rate = load_policy_rate(scrape_rate)
    px["TL_CASH"] = tl_cash_index(cal, rate)
    px = px[list(C.ASSETS)].dropna()
    return px, fx.reindex(px.index), rate
