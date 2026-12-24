"""Writes notebooks/*.ipynb from the cells below, so the notebooks are easy to review and diff."""
from pathlib import Path

import nbformat as nbf

SETUP = """import sys; sys.path.insert(0, "../src")
import pandas as pd
from IPython.display import display
from promo import causal, charts, config, elasticity, lift, load, powerbi
pd.options.display.float_format = "{:,.3f}".format
if config.SIMULATED: print("SIMULATED DATA: this run tests the method. No number here is a finding.")"""
PANEL = SETUP + "\ndf = lift.add_baseline(load.panel())"

NB = {
"01_data_model": [
"# 1. Data model\n**Question:** what is in the data, how much is sold on promotion, and can the data be trusted?\n\nThe workbook is loaded into DuckDB, then two SQL scripts build a star schema (`sql/01_star_schema.sql`) and a clean weekly panel (`sql/02_weekly_panel.sql`).",
SETUP + """
if config.SIMULATED:
    from promo.simulate import simulate
    raw = simulate()
else:
    raw = load.read_cached(load.find_workbook())
con = load.build(raw)
{k: len(v) for k, v in raw.items()}""",
"## Data quality\nRows dropped and why, plus duplicates at the store-product-week level (there should be none).",
"""display(con.execute("SELECT reason, count(*) AS n FROM excluded_rows GROUP BY 1 ORDER BY 2 DESC").df())
checks = con.execute('''SELECT (SELECT count(*) FROM fact_sales) AS fact_rows,
  (SELECT count(*) FROM weekly_panel) AS panel_rows,
  (SELECT count(*) FROM excluded_rows) AS excluded,
  (SELECT count(*) FROM (SELECT 1 FROM fact_sales GROUP BY week_end, store_id, upc HAVING count(*) > 1)) AS duplicate_keys,
  (SELECT count(*) FROM dim_store WHERE n_segments_in_source > 1) AS stores_with_two_segments,
  (SELECT count(*) FROM weekly_panel WHERE price > base_price * 1.001) AS price_above_base,
  (SELECT count(*) FROM weekly_panel WHERE abs(units * price - revenue) > 0.02 * revenue + 0.5) AS revenue_mismatch,
  (SELECT min(week_end) FROM fact_sales) AS first_week, (SELECT max(week_end) FROM fact_sales) AS last_week''').df()
display(checks.T)
c = checks.iloc[0]
assert c.fact_rows == c.panel_rows + c.excluded, "Rows were lost or doubled in a join"
assert c.duplicate_keys == 0, "More than one row per store, product and week\"""",
"## Business questions in SQL\nEach query is in `sql/03_business_questions.sql`.",
"""import re
text = (config.SQL_DIR / "03_business_questions.sql").read_text()
for name, q in re.findall(r"-- name: (\\w+)\\n(.*?;)", text, re.S):
    res = con.execute(q).df()
    res.to_csv(config.TABLES / f"m1_{name}.csv", index=False)
    print(name); display(res.head(20))
con.close()"""],
"02_price_elasticity": [
"# 2. Price elasticity\n**Question:** which products react most to a price cut?\n\nOne log-log regression per product. It separates the discount from in-store display and flyer support, and controls for store, month, year, the after-promotion dip and promotions on sister products. An elasticity of −2 means a 10% cut sells roughly 20% more units.\n\n**Read with care:** below −1, a price cut raises *revenue*. That does not mean it raises profit.",
PANEL + """
e = elasticity.by_product(df)
e.to_csv(config.TABLES / "m2_elasticity.csv", index=False)
display(e[["product", "category", "elasticity", "elasticity_lo", "elasticity_hi", "feature", "display", "n"]])""",
"charts.elasticity(e);",
"""display(e.groupby("category")["elasticity"].describe()[["count", "min", "50%", "max"]])
print("Products with a positive or unclear price effect, treat as not estimated:", int((e["elasticity_hi"] > 0).sum()), "of", len(e))"""],
"03_promo_lift": [
"# 3. Which promotions pay?\n**Question:** how much of what sells on promotion is extra, and what is left after the dip that follows and the sales taken from sister products?\n\n- **Baseline:** average sales of the same product in the same store in normal weeks up to 8 weeks either side.\n- **Net revenue** = extra revenue − after-promotion dip − sales taken from the same manufacturer's other products.\n- **Break-even margin:** the gross margin above which the promotion makes money. The data has no costs or display fees, so real break-evens are higher, above all for display and feature.",
PANEL + """
display(lift.coverage(df))
cannibal = lift.cannibalisation(df)
cannibal.to_csv(config.TABLES / "m3_cannibalisation.csv", index=False)
display(cannibal)
dip = lift.dip_profile(df); dip.to_csv(config.TABLES / "m3_dip.csv", index=False)
display(dip)""",
"""s = lift.scorecard(df, cannibal).sort_values("lift", ascending=False)
s.to_csv(config.TABLES / "m3_scorecard_mechanic.csv", index=False)
display(s.set_index("mechanic").T)
charts.hbar(s, "mechanic", "lift", "Extra units sold, by type of promotion",
            "Units against the normal-weeks baseline. Lines show 95% intervals.", "m3_lift", lo="lift_lo", hi="lift_hi");""",
"""charts.hbar(s.sort_values("net_revenue_pct", ascending=False), "mechanic", "net_revenue_pct", "What is left after the hidden costs",
            "Net revenue as a share of normal sales, after the dip and lost sister-product sales.", "m3_net_revenue");""",
"## Keep, fix or cut\nSplit by category, promotion type and depth of discount. **Keep** = pays at a 25% margin, **Fix** = pays only at 35–45%, **Cut** = loses money even at 45%. Groups under 200 store-weeks are left out.",
"""d = df.copy()
d["discount"] = pd.cut(d["depth"], [-1, 0.05, 0.15, 0.25, 1], labels=["0-5%", "5-15%", "15-25%", "25%+"]).astype(str)
grid = lift.scorecard(d, cannibal, by=("mechanic", "discount"))
grid = grid[grid["store_weeks"] >= 200]
grid.to_csv(config.TABLES / "m3_breakeven_grid.csv", index=False)
charts.breakeven_grid(grid)
r = lift.scorecard(d, cannibal, by=("category", "mechanic", "discount"))
r = r[r["store_weeks"] >= 200].copy()
low, mid, high = (f"profit_pct_at_{m:.0%}" for m in config.MARGIN_SCENARIOS)
r["verdict"] = ["Keep" if a > 0 else "Fix" if c > 0 else "Cut" for a, c in zip(r[low], r[high])]
r = r.sort_values(mid, ascending=False)
r.to_csv(config.TABLES / "m3_keep_fix_cut.csv", index=False)
display(r[["category", "mechanic", "discount", "store_weeks", "lift", "net_revenue_pct", "breakeven_margin", low, mid, high, "verdict"]])
display(r["verdict"].value_counts())"""],
"04_causal_check": [
"# 4. Is the lift really caused by the promotion?\n**Question:** would these sales have gone up anyway?\n\nDifference-in-differences: for the same product in the same week, compare stores starting a promotion with stores that aren't running one. Holidays and TV adverts hit both groups, so they cancel out.\n\n**What would make this wrong:** if the lines already diverge *before* the promotion, the stores weren't comparable. It only covers promotions that some stores ran and others didn't.",
PANEL + """
ev = causal.events(df)
print(f"{len(ev):,} comparisons, {ev['n_treated'].sum():,} promoted store-weeks")
es = causal.event_study(ev); es.to_csv(config.TABLES / "m4_event_study.csv", index=False)
display(es)
charts.event_study(es);""",
"""c = causal.summary(ev); c.to_csv(config.TABLES / "m4_did_vs_baseline.csv", index=False)
display(c)
print("Largest gap before the start, in log points:", round(es.loc[es["week"] < 0, "gap"].abs().max(), 3))"""],
"05_robustness": [
"# 5. Would the ranking survive someone trying to break it?\nThe lift is recomputed with different baselines, and in halves of the data. If promotion types swap places, the conclusion is fragile.",
SETUP + """
panel = load.panel()
def ranks(p, label, **kw):
    d = lift.add_baseline(p, **kw)
    return lift.scorecard(d, lift.cannibalisation(d), boot=2).set_index("mechanic")[["lift", "net_revenue_pct", "breakeven_margin"]].stack().rename(label)
half = panel["week_index"].max() // 2
stores = sorted(panel["store_id"].unique())
t = pd.concat([ranks(panel, "Main (8 weeks, mean)"), ranks(panel, "6 weeks", window=6), ranks(panel, "12 weeks", window=12),
               ranks(panel, "Wider coverage (12 weeks, 3 obs)", window=12, min_obs=3),
               ranks(panel, "Median baseline", how="median"),
               ranks(panel[panel["week_index"] <= half], "First half"), ranks(panel[panel["week_index"] > half].assign(week_index=lambda x: x["week_index"] - half), "Second half"),
               ranks(panel[panel["store_id"].isin(stores[::2])], "Half the stores"), ranks(panel[panel["store_id"].isin(stores[1::2])], "Other half")], axis=1)
t.to_csv(config.TABLES / "m5_robustness.csv")
for m in ["lift", "net_revenue_pct", "breakeven_margin"]:
    x = t.xs(m, level=1)
    print(m); display(x)
    print("Rank correlation with the main version:"); display(x.corr("spearman").iloc[0].to_frame().T)"""],
"06_powerbi_export": [
"# 6. Export for Power BI\nWrites a star schema to `dashboard/data/`. Build steps and DAX measures are in `dashboard/POWER_BI_GUIDE.md`.",
PANEL + """
con = load.connect()
files = powerbi.export(con, df, lift.cannibalisation(df), elasticity.by_product(df))
con.close(); files"""],
}

out = Path(__file__).resolve().parent / "notebooks"
for name, cells in NB.items():
    nb = nbf.v4.new_notebook(cells=[(nbf.v4.new_markdown_cell if c.startswith("#") else nbf.v4.new_code_cell)(c) for c in cells])
    for i, c in enumerate(nb.cells):
        c["id"] = f"{name[:2]}-{i}"          # stable ids keep git diffs clean
    nbf.write(nb, out / f"{name}.ipynb")
