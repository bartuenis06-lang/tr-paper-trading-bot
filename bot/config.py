"""Every assumption of the bot in one place. Change here, nowhere else."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE_DATA = ROOT / "site" / "data"
REF = ROOT / "data" / "reference"
POLICY_RATE_CSV = REF / "tcmb_policy_rate.csv"
ORDERS_CACHE = ROOT / "data" / "orders_snapshot.json"
TCMB_URL = ("https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Temel+Faaliyetler/"
            "Para+Politikasi/Merkez+Bankasi+Faiz+Oranlari/1+Hafta+Repo")

# --- Assets --------------------------------------------------------------
# key: (display name, Yahoo ticker, currency). TL_CASH and USD are synthetic.
ASSETS = {
    "TL_CASH": ("TL Nakit (politika faizi)", None, "TRY"),
    "BIST30":  ("BIST 30 endeksi", "XU030.IS", "TRY"),
    "SP500":   ("S&P 500 (SPY)", "SPY", "USD"),
    "NASDAQ":  ("Nasdaq 100 (QQQ)", "QQQ", "USD"),
    "GOLD":    ("Altın (GLD)", "GLD", "USD"),
    "UST":     ("ABD 7-10Y Tahvil (IEF)", "IEF", "USD"),
    "USD":     ("Dolar nakit", None, "USD"),
}
FX_TICKER = "TRY=X"
RISKY = [a for a in ASSETS if a != "TL_CASH"]

# --- Costs (bps of traded value) -- ASSUMPTIONS, not quoted broker fees ---
# USD assets include an FX-conversion spread. Edit to match your broker.
COST_BPS = {"TL_CASH": 0, "BIST30": 10, "SP500": 25, "NASDAQ": 25,
            "GOLD": 25, "UST": 25, "USD": 15}

# --- Model (fixed before looking at results) ------------------------------
TREND_LOOKBACK = 252      # trading days: asset must have beaten TL cash over ~1y
VOL_LOOKBACK = 63         # ~3 months of daily returns for risk estimates
VOL_TARGET = 0.15         # target annual portfolio volatility (TRY terms)
MAX_WEIGHT = 0.40         # per risky asset
REBALANCE_BAND = 0.05     # (s,S) band; may be replaced by the dev-period choice
BAND_GRID = [0.0, 0.025, 0.05, 0.10]   # the only parameter tuned (dev period only)
EXECUTION_LAG = 1         # decide at close t, fill at close t+1
DECISION_FREQ = "W"       # v2: decide only at the last trading day of each week
                          # (v1 decided daily: ~8x/yr turnover, ~3%/yr costs in dev)

# --- Backtest periods ----------------------------------------------------------
DATA_START = "2013-01-01"
DEV = ("2015-01-01", "2020-12-31")
HOLDOUT = ("2021-01-01", "2025-12-31")

# --- Paper trading ------------------------------------------------------------
INCEPTION_DECISION = "2026-12-04"   # first decision at this close; fills next trading day
INITIAL_CAPITAL = 100_000.0         # TRY
BENCHMARKS = {"TL Mevduat": "TL_CASH", "BIST 30": "BIST30", "S&P 500 (TL)": "SP500"}
US_CLOSE_UTC_HOUR = 21              # bars dated today are dropped before this UTC hour
