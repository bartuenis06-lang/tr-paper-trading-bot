# Bot vs. Me — a multi-asset paper-trading bot for a Turkish investor

A rules-based allocation bot across Turkish and US assets, run live on paper money
next to my own discretionary decisions. Updated every weekday night by GitHub Actions,
published on a public dashboard (Netlify).

**Dashboard:** https://tr-paper-trading-bot.netlify.app · **Start:** 2026-12-03 · **Capital:** 100,000 TRY (virtual)

## Why
A TRY-based investor's main risk is not stock selection but currency and inflation:
in my BIST 30 project, every stock strategy lost ~40% in USD in 2018. This bot spreads
risk across asset classes reachable from Türkiye and uses simple, documented rules.

## Universe
TL cash (CBRT policy rate) · BIST 30 · S&P 500 (SPY) · Nasdaq 100 (QQQ) · Gold (GLD) ·
US 7–10y Treasuries (IEF) · USD cash. All valued in TRY; USD assets converted with USD/TRY.

## The rule (fixed before testing)
1. **Trend filter** — an asset is eligible only if it beat TL cash over the last ~1 year (252 days).
2. **Risk budget** — eligible assets get weights ∝ 1 / volatility (63 days), max 40% each.
3. **Volatility target** — if expected portfolio volatility (Ledoit-Wolf covariance) exceeds 15%/yr,
   the risky sleeve is scaled down; the rest stays in TL cash.
4. **(s,S) rebalancing band** — decisions weekly; trade back to target only if some weight drifted
   more than 5 pp. Borrowed from inventory theory: trading cost ≈ ordering cost, tracking error ≈ holding cost.
5. **Execution** — decide at the close, trade at the next trading day's close; costs 10–25 bps per side
   (assumptions, incl. FX spread).

## Backtest (TRY, net of costs)
The rebalancing band is the only tuned parameter and was chosen on 2015–2020 only.

| Strategy | CAGR TRY | CAGR USD | Volatility | Sharpe | Max DD | Turnover/yr |
|---|---|---|---|---|---|---|
| **Development 2015–2020** | | | | | | |
| Bot | 28.5% | 6.1% | 14.8% | 1.01 | -10.9% | 3.5x |
| TL Mevduat | 11.4% | -8.0% | 0.5% | – | 0.0% | 0.0x |
| BIST 30 | 7.5% | -11.3% | 22.0% | -0.05 | -32.2% | 0.0x |
| S&P 500 (TL) | 36.5% | 12.7% | 24.9% | 0.91 | -36.6% | 0.0x |
| Eşit ağırlık (6 varlık) | 29.1% | 6.5% | 16.7% | 0.93 | -24.8% | 0.1x |
| **Holdout 2021–2025** | | | | | | |
| Bot | 54.4% | 8.7% | 14.2% | 1.38 | -15.3% | 2.9x |
| TL Mevduat | 27.3% | -10.4% | 1.2% | – | 0.0% | 0.0x |
| BIST 30 | 49.6% | 5.3% | 29.3% | 0.68 | -22.0% | 0.0x |
| S&P 500 (TL) | 62.4% | 14.3% | 24.0% | 1.10 | -31.7% | 0.0x |
| Eşit ağırlık (6 varlık) | 55.6% | 9.5% | 17.5% | 1.19 | -29.9% | 0.1x |

**Reading it honestly**
* The bot's edge is **risk control, not return**: its drawdowns were about half of the simple
  6-asset equal-weight portfolio, but it earned slightly less, and less than the S&P 500 in TRY.
* **Design change disclosed:** the first version decided daily; on 2015–2020 it turned over the
  portfolio 8.2x a year, so decisions became weekly. Its 2021–2025 result had already
  been seen (52.3% CAGR), so the holdout is not perfectly blind.
* TL cash = policy rate; real deposits/money-market funds earn less after tax and spreads.

## Live paper trading
* **Bot**: follows the rule automatically.
* **Me**: I submit full target allocations from the dashboard (password-protected).
  An order fills at the close of the first trading day after the Istanbul date it was placed.
* Benchmarks: TL deposit (policy rate), BIST 30, S&P 500 in TRY — all from the same start.

## Architecture
```
GitHub Actions (weekdays 01:15 Istanbul)
  └─ python -m bot.run   → Yahoo prices + CBRT rate + order book → site/data/state.json → commit
Netlify
  ├─ site/                static dashboard (Chart.js), redeployed on every commit
  └─ /api/orders          function: public GET, password-protected POST, stored in Netlify Blobs
```

## Run locally
```bash
pip install -r requirements.txt
pytest -q
python -m bot.run          # writes site/data/state.json
```

## Limitations
* One month of live results is mostly noise.
* Prices are end-of-day Yahoo Finance data; BIST 30 is a price index (no dividends).
* Costs are assumptions, taxes ignored, no slippage model.

*Educational project with virtual money; not investment advice.*
