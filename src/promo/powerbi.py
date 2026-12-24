"""Exports for Power BI: one simple Excel table for the browser version, and a full star schema for Power BI Desktop."""
import numpy as np
import pandas as pd

from . import config
from .lift import KEYS, pooled_rate


def fact_table(df, cannibal):
    """Same arithmetic as lift.scorecard, but per row, so the dashboard can slice it any way."""
    f = df.sort_values(KEYS + ["week_index"]).copy()
    has, promo = f["baseline"].notna(), f["promoted"]
    dip = ~promo & (f["weeks_since"] <= config.DIP_WEEKS)
    last = f["mechanic"].where(promo).groupby([f[k] for k in KEYS]).ffill()
    f["promo_mechanic"] = np.where(promo, f["mechanic"], np.where(dip, last, "No promotion"))
    f["row_type"] = np.select([promo, dip], ["Promoted", "After promotion"], "Normal")
    rate = pooled_rate(cannibal)
    value = f["incremental"] * f["base_price"]
    f["base_value"] = (f["baseline"] * f["base_price"]).where(promo & has, 0)
    f["inc_units"] = f["incremental"].where(promo & has, 0)
    f["baseline_units"] = f["baseline"].where(promo & has, 0)
    f["inc_revenue"] = (f["units"] * f["price"] - f["baseline"] * f["base_price"]).where(promo & has, 0)
    f["inc_value"] = value.where(promo & has, 0)
    f["dip_value"] = value.where(dip & has, 0)
    f["cannibal_value"] = (value * rate).where(promo & has, 0)
    cols = ["week_end", "store_id", "upc", "row_type", "promo_mechanic", "units", "revenue", "price", "base_price", "depth",
            "baseline_units", "inc_units", "base_value", "inc_revenue", "inc_value", "dip_value", "cannibal_value"]
    out = f[cols]
    num = out.select_dtypes("float").columns
    return out.assign(**{c: out[c].round(4) for c in num})


def simple_table(df, cannibal):
    """Monthly totals in one flat table: small enough to upload in a browser, and no relationships to set up."""
    f = fact_table(df, cannibal)
    f = f.join(df[["category", "manufacturer", "product", "segment"]])
    f["Month"] = f["week_end"].dt.to_period("M").dt.to_timestamp()
    band = pd.cut(f["depth"], [-1, 0.05, 0.15, 0.25, 1], labels=["0-5%", "5-15%", "15-25%", "25%+"]).astype(str)
    f["Discount"] = np.where(f["row_type"] == "Promoted", band, f["row_type"])
    names = {"category": "Category", "manufacturer": "Manufacturer", "product": "Product", "segment": "Store type",
             "row_type": "Week type", "promo_mechanic": "Promotion", "units": "Units", "revenue": "Revenue",
             "baseline_units": "Normal units", "inc_units": "Extra units", "base_value": "Normal value",
             "inc_revenue": "Extra revenue", "inc_value": "Extra value", "dip_value": "Dip value",
             "cannibal_value": "Sister value"}
    f = f.rename(columns=names)
    keys = ["Month", "Category", "Manufacturer", "Product", "Store type", "Week type", "Promotion", "Discount"]
    sums = [c for c in names.values() if c not in keys]
    out = f.groupby(keys, as_index=False)[sums].sum()
    out[sums] = out[sums].round(2)
    return out


def write_simple(df, cannibal):
    t = simple_table(df, cannibal)
    path = config.POWERBI.parent / "promo_scorecard.xlsx"
    from openpyxl.worksheet.table import Table
    with pd.ExcelWriter(path, engine="openpyxl", datetime_format="yyyy-mm-dd") as xl:
        t.to_excel(xl, sheet_name="Promo", index=False)
        ws = xl.sheets["Promo"]
        ws.add_table(Table(displayName="Promo", ref=ws.dimensions))
    return path


def export(con, df, cannibal, elasticities):
    fact_table(df, cannibal).to_csv(config.POWERBI / "fact_sales.csv", index=False)
    for t in ("dim_product", "dim_store", "dim_week"):
        con.execute(f"SELECT * FROM {t} ORDER BY 1").df().to_csv(config.POWERBI / f"{t}.csv", index=False)
    elasticities.to_csv(config.POWERBI / "product_elasticity.csv", index=False)
    write_simple(df, cannibal)
    return sorted(p.name for p in config.POWERBI.glob("*.csv"))
