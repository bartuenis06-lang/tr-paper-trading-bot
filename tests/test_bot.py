"""Synthetic-data tests: no look-ahead, order timing, costs, validation."""
import numpy as np
import pandas as pd
import pytest

from bot import config as C, engine as E, model as M, paper as P


def _prices(n=400, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2024-01-01", periods=n)
    data = {"TL_CASH": np.cumprod(np.full(n, 1 + 0.30 / 252))}
    for i, a in enumerate(C.RISKY):
        data[a] = 100 * np.exp(np.cumsum(rng.normal(0.002 * (i % 3), 0.01 + 0.003 * i, n)))
    return pd.DataFrame(data, index=idx)[list(C.ASSETS)]


def test_model_has_no_lookahead():
    px = _prices()
    t = px.index[300]
    w1 = M.target_weights(px, t)
    px2 = px.copy()
    px2.loc[px2.index > t] *= 5.0
    pd.testing.assert_series_equal(w1, M.target_weights(px2, t))


def test_model_constraints():
    w = M.target_weights(_prices(), _prices().index[-1])
    assert w.sum() == pytest.approx(1)
    assert (w >= 0).all() and (w[C.RISKY] <= C.MAX_WEIGHT + 1e-9).all()


def test_all_cash_when_nothing_beats_cash():
    px = _prices()
    px["TL_CASH"] = np.cumprod(np.full(len(px), 1 + 3.0 / 252))   # absurd 300% rate
    w = M.target_weights(px, px.index[-1])
    assert w["TL_CASH"] == pytest.approx(1)


def test_fill_is_next_trading_day_after_submission():
    idx = pd.bdate_range("2026-12-01", periods=10)
    orders = [{"submitted_at": "2026-12-04T20:30:00+00:00",   # Fri 23:30 Istanbul
               "weights": {"SP500": 100}}]
    sched = P.schedule_user_orders(orders, idx, idx[0])
    assert list(sched)[0] == pd.Timestamp("2026-12-07")      # Monday close
    late = [{"submitted_at": "2026-12-04T21:30:00+00:00",     # Sat 00:30 Istanbul
             "weights": {"SP500": 100}}]
    assert list(P.schedule_user_orders(late, idx, idx[0]))[0] == pd.Timestamp("2026-12-07")


@pytest.mark.parametrize("w", [{"SP500": 50}, {"SP500": -10, "USD": 110}, {"FOO": 100}, {"SP500": "x"}])
def test_invalid_orders_rejected(w):
    assert P.validate(w) is None


def test_costs_charged_on_trade():
    px = _prices()
    px.loc[:, :] = 100.0
    px["TL_CASH"] = 1.0
    tgt = pd.Series({"SP500": 1.0})
    sched = {"done": False}
    def decide(t, w):
        if not sched["done"]:
            sched["done"] = True
            return tgt
        return None
    res = E.simulate(px, px.index[0], None, decide, initial=100_000)
    assert res.trades[0]["date"] == px.index[1].strftime("%Y-%m-%d")
    assert res.values.iloc[-1] == pytest.approx(100_000 * (1 - C.COST_BPS["SP500"] / 1e4))


def test_weekly_decisions_only_on_last_day_of_week():
    idx = pd.bdate_range("2026-11-02", periods=15)
    assert E.is_last_day_of_period(idx, pd.Timestamp("2026-11-06"), "W")
    assert not E.is_last_day_of_period(idx, pd.Timestamp("2026-11-05"), "W")
