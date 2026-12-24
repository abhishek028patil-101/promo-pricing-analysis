"""Paths and the few choices that drive the analysis, in one place."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = ROOT / "sql"
RAW_DIR = ROOT / "data" / "raw" / "dunnhumby"

# PROMO_SIMULATED=1 runs everything on made-up data and writes to simulated/, never to outputs/.
SIMULATED = os.environ.get("PROMO_SIMULATED") == "1"
_BASE = ROOT / "simulated" if SIMULATED else ROOT
DB_PATH = _BASE / "data" / "processed" / "promo.duckdb"
FIGURES = _BASE / "outputs" / "figures"
TABLES = _BASE / "outputs" / "tables"
POWERBI = _BASE / "dashboard" / "data"
for _d in (DB_PATH.parent, FIGURES, TABLES, POWERBI):
    _d.mkdir(parents=True, exist_ok=True)

# Every promoted store-product-week gets exactly one mechanic. Order fixes the colours in charts.
MECHANICS = ["Feature + display", "Display only", "Feature only", "Price cut only"]

BASELINE_WEEKS = 8       # look this many weeks either side for normal sales
BASELINE_MIN_OBS = 4     # need at least this many normal weeks, otherwise no estimate
DIP_WEEKS = 4            # weeks after a promotion checked for a stockpiling dip
MARGIN_SCENARIOS = [0.25, 0.35, 0.45]  # assumed gross margins; the data has no costs
