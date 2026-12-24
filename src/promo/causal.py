"""Second opinion on lift: difference-in-differences between stores that ran a promotion and stores that didn't.

For each product and week, compare stores starting a promotion with stores selling the same product at the same time
without one. A chain-wide shock (holiday, TV advert) hits both groups, so it cancels out. The baseline method can't do that.
"""
import numpy as np
import pandas as pd

from . import config
from .lift import _grid

PRE = 4      # weeks before the start used as the "before" period
CLEAN = 6    # both groups must be free of promotions for this many weeks before


def events(df, min_treated=3, min_control=5):
    """One row per product, start week and mechanic: the effect at each week relative to the start (0 = first week)."""
    ln = np.log(_grid(df, "units"))
    mech = df.assign(m=pd.Categorical(df["mechanic"], ["No promotion"] + config.MECHANICS).codes)
    code = _grid(mech, "m").fillna(0).to_numpy().astype(int)
    lnb = np.log(_grid(df, "baseline")).to_numpy()
    upcs, y = ln.index.get_level_values("upc").to_numpy(), ln.to_numpy()
    on, rows = code > 0, []
    for u in np.unique(upcs):
        r = np.flatnonzero(upcs == u)
        for t in range(CLEAN, y.shape[1]):
            window = y[r, t - PRE:t + 1]
            clean = ~on[r, t - CLEAN:t].any(axis=1) & np.isfinite(window).all(axis=1)
            ctrl = clean & ~on[r, t]
            if ctrl.sum() < min_control:
                continue
            for m, name in enumerate(config.MECHANICS, start=1):
                tr = clean & (code[r, t] == m)
                if tr.sum() < min_treated:
                    continue
                gap = window[tr].mean(axis=0) - window[ctrl].mean(axis=0)
                # naive = same rows measured with the baseline method, for a like-for-like comparison
                rows.append({"upc": u, "week_index": t + 1, "mechanic": name, "n_treated": int(tr.sum()),
                             "n_control": int(ctrl.sum()), "effect": gap[-1] - gap[:-1].mean(),
                             "baseline_method": np.nanmean(y[r[tr], t] - lnb[r[tr], t]) if np.isfinite(lnb[r[tr], t]).any() else np.nan,
                             **{f"k{k}": gap[k + PRE] - gap[PRE - 1] for k in range(-PRE, 1)}})
    return pd.DataFrame(rows)


def _wmean(d, col):
    """Average weighted by treated stores, with errors clustered by week."""
    d = d.dropna(subset=[col])
    w = d["n_treated"] / d["n_treated"].sum()
    m = (w * d[col]).sum()
    se = np.sqrt(((w * (d[col] - m)).groupby(d["week_index"]).sum() ** 2).sum())
    return m, m - 1.96 * se, m + 1.96 * se


def summary(ev):
    rows = []
    for name in config.MECHANICS:
        d = ev[ev["mechanic"] == name].dropna(subset=["baseline_method"])
        if len(d) < 5:
            continue
        m, lo, hi = _wmean(d, "effect")
        rows.append({"mechanic": name, "events": len(d), "did_lift": np.expm1(m), "did_lo": np.expm1(lo),
                     "did_hi": np.expm1(hi), "baseline_lift_same_events": np.expm1(_wmean(d, "baseline_method")[0])})
    return pd.DataFrame(rows)


def event_study(ev):
    """Gap between the two groups by week. Weeks before 0 should sit near zero, otherwise the groups weren't comparable."""
    rows = []
    for k in range(-PRE, 1):
        m, lo, hi = _wmean(ev, f"k{k}")
        rows.append({"week": k, "gap": m, "lo": lo, "hi": hi})
    return pd.DataFrame(rows)
