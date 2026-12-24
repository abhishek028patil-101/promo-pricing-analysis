"""What each promotion added: baseline, incremental sales, the dip afterwards, and sales taken from sister products."""
import numpy as np
import pandas as pd

from . import config

KEYS = ["store_id", "upc"]


def _grid(df, col):
    """Store-product rows x week columns, NaN where there was no sale."""
    return df.pivot(index=KEYS, columns="week_index", values=col).reindex(columns=range(1, int(df["week_index"].max()) + 1))


def _weeks_since_promo(on):
    """1 = first week after a promotion ends, 2 = second... NaN while on promotion or before the first one."""
    out, run = np.full(on.shape, np.nan), np.full(on.shape[0], np.nan)
    for t in range(on.shape[1]):
        run = np.where(on[:, t], 0, run + 1)
        out[:, t] = np.where(run > 0, run, np.nan)
    return out


def add_baseline(panel, window=config.BASELINE_WEEKS, how="mean", min_obs=config.BASELINE_MIN_OBS):
    """Baseline = average units of the same product in the same store in nearby normal weeks.

    Normal = not promoted and not in the 4 weeks after a promotion, when sales may be depressed by stockpiling.
    Rows without enough normal weeks get no baseline and are left out, rather than guessed.
    """
    df = panel.sort_values(KEYS + ["week_index"]).reset_index(drop=True)
    units = _grid(df, "units")
    on = _grid(df.assign(p=(df["mechanic"] != "No promotion").astype(float)), "p").fillna(0).to_numpy() > 0
    since = _weeks_since_promo(on)
    normal = np.where(on | (since <= config.DIP_WEEKS), np.nan, units.to_numpy())
    n, T = normal.shape
    padded = np.pad(normal, ((0, 0), (window, window)), constant_values=np.nan)
    stack = np.stack([padded[:, window + k: window + k + T] for k in range(-window, window + 1) if k != 0])
    count = np.isfinite(stack).sum(axis=0)
    with np.errstate(all="ignore"):
        if how == "median":
            base = np.full((n, T), np.nan)
            ok = count >= min_obs
            base[ok] = np.nanmedian(stack[:, ok], axis=0)
        else:
            base = np.where(count >= min_obs, np.nansum(stack, axis=0) / count, np.nan)
    row = units.index.get_indexer(pd.MultiIndex.from_frame(df[KEYS]))
    col = df["week_index"].to_numpy() - 1
    df["baseline"], df["weeks_since"] = base[row, col], since[row, col]
    df["promoted"] = df["mechanic"] != "No promotion"
    df["incremental"] = df["units"] - df["baseline"]
    return df


def cannibalisation(df):
    """Units lost by the same manufacturer's other products (same category and store) per extra unit sold on promotion.

    Compares stores within the same week, so chain-wide events such as holidays cancel out. The estimate is a ratio:
    how much sister products fall per extra promotion, over how much promoted products gain per extra promotion.
    (Regressing losses directly on units gained understates the effect, because units gained is a noisy measure.)
    """
    d = df.dropna(subset=["baseline"])
    keys = ["category", "manufacturer", "week_index", "store_id"]
    promoted = d[d["promoted"]].groupby(keys)["incremental"].agg(x="sum", z="size")
    calm = d[~d["promoted"] & ~(d["weeks_since"] <= config.DIP_WEEKS)]
    sisters = calm.groupby(keys)["incremental"].sum().rename("y")
    m = pd.concat([sisters, promoted], axis=1).dropna(subset=["y"]).fillna({"x": 0, "z": 0}).reset_index()
    rows = []
    for cat, g in [("All", m)] + list(m.groupby("category")):
        cell = [g["category"], g["manufacturer"], g["week_index"]]
        x, y, z = (g[c] - g.groupby(cell)[c].transform("mean") for c in ("x", "y", "z"))
        gain = (z * x).sum()
        if gain <= 0:
            continue
        b = (z * y).sum() / gain
        score = (z * (y - b * x)).groupby(g["week_index"]).sum()
        se = np.sqrt((score**2).sum()) / gain
        rows.append({"category": cat, "units_per_extra_unit": b, "ci_lo": b - 1.96 * se, "ci_hi": b + 1.96 * se,
                     "store_weeks": len(g)})
    return pd.DataFrame(rows)


def pooled_rate(cannibal):
    """One rate for all categories: the separate ones are too uncertain to tell apart (frozen pizza above all)."""
    return min(cannibal.set_index("category").loc["All", "units_per_extra_unit"], 0)


def scorecard(df, cannibal, by=("mechanic",), boot=300, seed=0):
    """Lift, net revenue and break-even margin per group.

    Net revenue counts the dip after the promotion and the sales taken from sister products.
    Break-even margin: the gross margin above which the promotion makes money. The data has no costs or
    promotion fees, so this says what would have to be true instead of claiming a profit.
    """
    by = list(by)
    p = df[df["promoted"] & df["baseline"].notna()].copy()
    p["base_value"] = p["baseline"] * p["base_price"]
    p["inc_revenue"] = p["units"] * p["price"] - p["base_value"]
    p["inc_value"] = p["incremental"] * p["base_price"]
    # dip: sales against baseline in weeks 1-4 after, credited to the promotion that just ended
    ordered = df.sort_values(KEYS + ["week_index"])
    last = ordered[by + ["promoted"]].copy()
    for c in by:
        last[c] = ordered[c].where(ordered["promoted"]).groupby([ordered[k] for k in KEYS]).ffill()
    after = ordered[(ordered["weeks_since"] <= config.DIP_WEEKS) & ordered["baseline"].notna()]
    dip = (after["incremental"] * after["base_price"]).groupby([last.loc[after.index, c] for c in by]).sum()
    p["cannibal_value"] = p["inc_value"] * pooled_rate(cannibal)

    g = p.groupby(by, observed=True)
    out = g.agg(store_weeks=("units", "size"), avg_discount=("depth", "mean"), baseline_units=("baseline", "sum"),
                incremental_units=("incremental", "sum"), base_value=("base_value", "sum"),
                inc_revenue=("inc_revenue", "sum"), inc_value=("inc_value", "sum"), cannibal_value=("cannibal_value", "sum"))
    out["dip_value"] = dip.reindex(out.index).fillna(0).clip(upper=0)
    out["lift"] = out["incremental_units"] / out["baseline_units"]
    lost = out["dip_value"] + out["cannibal_value"]
    out["net_revenue"] = out["inc_revenue"] + lost
    out["net_revenue_pct"] = out["net_revenue"] / out["base_value"]
    net_value = out["inc_value"] + lost
    out["breakeven_margin"] = np.where(net_value > 0, 1 - out["net_revenue"] / net_value, np.nan)
    for m in config.MARGIN_SCENARIOS:
        out[f"profit_pct_at_{m:.0%}"] = (out["net_revenue"] - (1 - m) * net_value) / out["base_value"]
    # 95% interval for lift: resample whole weeks, because stores run the same promotions together
    rng, weeks = np.random.default_rng(seed), np.sort(p["week_index"].unique())
    w = rng.multinomial(len(weeks), np.full(len(weeks), 1 / len(weeks)), size=boot)
    lo, hi = {}, {}
    for key, sub in p.groupby(by if len(by) > 1 else by[0], observed=True):
        s = sub.groupby("week_index")[["incremental", "baseline"]].sum().reindex(weeks, fill_value=0).to_numpy()
        with np.errstate(all="ignore"):
            r = (w @ s[:, 0]) / (w @ s[:, 1])
        lo[key], hi[key] = np.nanpercentile(r, [2.5, 97.5])
    out["lift_lo"], out["lift_hi"] = pd.Series(lo), pd.Series(hi)
    return out.reset_index()


def dip_profile(df):
    """Average sales against baseline in each of the weeks after a promotion."""
    a = df[(df["weeks_since"] <= config.DIP_WEEKS) & df["baseline"].notna()]
    s = a.groupby("weeks_since")[["incremental", "baseline"]].sum()
    return (s["incremental"] / s["baseline"]).rename("vs_baseline").reset_index()


def coverage(df):
    p = df[df["promoted"]]
    return p.groupby("category")["baseline"].agg(promoted_store_weeks="size", with_baseline="count").assign(
        share=lambda x: x["with_baseline"] / x["promoted_store_weeks"]).reset_index()
