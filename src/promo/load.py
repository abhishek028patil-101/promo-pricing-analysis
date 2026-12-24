"""Read the dunnhumby workbook into DuckDB, then run the SQL model on top of it."""
import re

import duckdb
import openpyxl
import pandas as pd

from . import config

# How to recognise each table inside the workbook: columns that must be in its header row.
SIGNATURES = {
    "raw_stores": {"STORE_ID", "SEG_VALUE_NAME"},
    "raw_products": {"UPC", "MANUFACTURER", "CATEGORY"},
    "raw_transactions": {"WEEK_END_DATE", "STORE_NUM", "UPC", "UNITS", "BASE_PRICE"},
}


def find_workbook():
    files = sorted(p for p in config.RAW_DIR.glob("*.xlsx") if not p.name.startswith("~$"))
    if len(files) != 1:
        raise FileNotFoundError(f"Expected exactly one .xlsx in {config.RAW_DIR}, found {len(files)}. "
                                "See data/raw/dunnhumby/README.md.")
    return files[0]


def read_workbook(path) -> dict:
    """Find the three tables by their header row, so sheet names and title rows don't matter."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    found = {}
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        for _, row in zip(range(10), rows):
            header = [re.sub(r"\W+", "_", str(c).strip()).upper() if c is not None else None for c in row]
            name = next((t for t, sig in SIGNATURES.items() if sig <= set(header)), None)
            if name:
                keep = [i for i, h in enumerate(header) if h]
                data = [[r[i] if i < len(r) else None for i in keep] for r in rows]
                found[name] = pd.DataFrame(data, columns=[header[i] for i in keep]).dropna(how="all")
                break
    wb.close()
    missing = set(SIGNATURES) - set(found)
    if missing:
        raise ValueError(f"Could not find {sorted(missing)} in {path}")
    return found


def read_cached(path) -> dict:
    """Excel is slow to parse, so keep a copy and reuse it until the workbook changes."""
    cache = config.DB_PATH.parent / "workbook.pkl"
    stamp = (path.name, path.stat().st_size, path.stat().st_mtime_ns)
    if cache.exists():
        saved = pd.read_pickle(cache)
        if saved["stamp"] == stamp:
            return saved["tables"]
    tables = read_workbook(path)
    pd.to_pickle({"stamp": stamp, "tables": tables}, cache)
    return tables


def run_sql(con, name):
    con.execute((config.SQL_DIR / name).read_text())


def build(tables: dict, db_path=None):
    """Load raw tables and build the star schema and weekly panel. Returns an open connection."""
    con = duckdb.connect(str(db_path or config.DB_PATH))
    for name, df in tables.items():
        con.register("tmp_df", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM tmp_df")
        con.unregister("tmp_df")
    for script in ("01_star_schema.sql", "02_weekly_panel.sql"):
        run_sql(con, script)
    return con


def connect():
    if not config.DB_PATH.exists():
        raise FileNotFoundError("Database not built yet. Run notebook 01 first.")
    return duckdb.connect(str(config.DB_PATH), read_only=True)


def panel(con=None) -> pd.DataFrame:
    own = con is None
    con = con or connect()
    df = con.execute("SELECT * FROM weekly_panel ORDER BY store_id, upc, week_end").df()
    if own:
        con.close()
    df["week_end"] = pd.to_datetime(df["week_end"])
    return df
