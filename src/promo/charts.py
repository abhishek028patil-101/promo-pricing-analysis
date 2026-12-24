"""Charts, one function each. Every chart on simulated data says so on its face."""
import matplotlib.pyplot as plt
import numpy as np

from . import config

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": INK, "axes.edgecolor": GRID, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.axisbelow": True, "figure.dpi": 110, "savefig.dpi": 200})


def _finish(fig, ax, title, subtitle, name):
    fig.tight_layout(rect=(0, 0.03, 1, 1 - 0.85 / fig.get_figheight()))
    h = fig.get_figheight()
    fig.text(0.02, 1 - 0.18 / h, title, fontsize=13, fontweight="bold", va="top")
    fig.text(0.02, 1 - 0.50 / h, subtitle, fontsize=9.5, color=MUTED, va="top")
    if config.SIMULATED:
        fig.text(0.98, 0.01, "SIMULATED DATA: method test, not a finding", ha="right", fontsize=9, color="#dc3c3d", weight="bold")
    fig.savefig(config.FIGURES / f"{name}.png")
    return fig


def hbar(d, label, value, title, subtitle, name, pct=True, lo=None, hi=None, ref=None):
    """One horizontal bar per row, value at the tip (after the interval if there is one)."""
    d = d.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 1.6 + 0.42 * len(d)))
    y, v = np.arange(len(d)), d[value].to_numpy(float)
    ax.barh(y, v, height=0.5, color=BLUE)
    tip_hi, tip_lo = v.copy(), v.copy()
    if lo:
        ax.hlines(y, d[lo], d[hi], color=INK, lw=1.2)
        tip_hi, tip_lo = d[hi].to_numpy(float), d[lo].to_numpy(float)
    span = max(np.nanmax(tip_hi), 0) - min(np.nanmin(tip_lo), 0)
    for yi, vi, a, b in zip(y, v, tip_lo, tip_hi):
        if np.isfinite(vi):
            neg = vi < 0
            ax.text((a if neg else b) + (-1 if neg else 1) * 0.015 * span, yi, f"{vi:+.0%}" if pct else f"{vi:,.2f}",
                    va="center", ha="right" if neg else "left")
    if ref:
        ax.axvline(ref[0], color=MUTED, lw=1.5, ls=(0, (6, 4)))
        ax.text(ref[0], len(d) - 0.45, f" {ref[1]}", color=MUTED, fontsize=9)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(y, d[label])
    ax.margins(x=0.14)
    ax.xaxis.set_major_formatter((lambda x, _: f"{x:.0%}") if pct else (lambda x, _: f"{x:g}"))
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.tick_params(length=0)
    return _finish(fig, ax, title, subtitle, name)


def elasticity(d, name="m2_elasticity"):
    """Dot and 95% interval per product, one panel per category."""
    cats = sorted(d["category"].unique())
    sizes = [max((d["category"] == c).sum(), 2) for c in cats]
    fig, axes = plt.subplots(len(cats), 1, figsize=(8.5, 1.6 + 0.24 * sum(sizes) + 0.45 * len(cats)), sharex=True,
                             gridspec_kw={"height_ratios": sizes}, squeeze=False)
    for ax, c in zip(axes[:, 0], cats):
        g = d[d["category"] == c].sort_values("elasticity", ascending=False)
        y = np.arange(len(g))
        ax.hlines(y, g["elasticity_lo"], g["elasticity_hi"], color=BLUE, lw=2, alpha=0.4)
        ax.scatter(g["elasticity"], y, s=45, color=BLUE, zorder=3, edgecolor="white", linewidth=1.5)
        ax.axvline(-1, color=MUTED, lw=1.5, ls=(0, (6, 4)))
        ax.set_yticks(y, g["product"], fontsize=8)
        ax.set_ylim(-0.7, len(g) - 0.3)
        ax.set_title(c.title(), loc="left", fontsize=10, color=INK, weight="bold")
        ax.grid(axis="x", color=GRID, lw=0.8)
        ax.tick_params(length=0)
    axes[-1, 0].set_xlabel("Price elasticity (change in units, %, for a 1% price change)")
    return _finish(fig, axes[0, 0], "How strongly shoppers react to a price cut, by product",
                   "Left of the dashed line (−1): a price cut raises revenue. Lines show 95% intervals.", name)


def event_study(d, name="m4_event_study"):
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.fill_between(d["week"], d["lo"], d["hi"], color=BLUE, alpha=0.12, lw=0)
    ax.plot(d["week"], d["gap"], color=BLUE, lw=2, marker="o", ms=8, mec="white", mew=1.5)
    ax.axhline(0, color=MUTED, lw=1)
    last = d.iloc[-1]
    ax.annotate(f"{np.expm1(last['gap']):+.0%} units", (last["week"], last["gap"]), xytext=(-10, 0), ha="right",
                va="center", textcoords="offset points", weight="bold")
    ax.set_xticks(d["week"], ["Start week" if k == 0 else f"{k}" for k in d["week"]])
    ax.set_xlabel("Weeks before the promotion starts")
    ax.set_ylabel("Gap in log units")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.tick_params(length=0)
    return _finish(fig, ax, "Promoted stores against stores without the promotion",
                   "Same product, same weeks. A flat line before the start means the groups were comparable.", name)


def breakeven_grid(d, name="m3_breakeven_grid"):
    """Break-even margin by promotion type (rows) and discount depth (columns). Darker = harder to make money."""
    from matplotlib.colors import LinearSegmentedColormap
    t = d.pivot(index="mechanic", columns="discount", values="breakeven_margin").reindex(config.MECHANICS)
    cols = [c for c in ["0-5%", "5-15%", "15-25%", "25%+"] if c in t]
    t, v = t[cols], t[cols].to_numpy(float)
    cmap = LinearSegmentedColormap.from_list("blue", ["#cce3fd", "#84b9f3", "#257de0", "#0e3d7e"])
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.imshow(np.clip(v, 0, 1), cmap=cmap, vmin=0, vmax=1, aspect="auto")
    for i, j in np.ndindex(v.shape):
        ok = np.isfinite(v[i, j])
        ax.text(j, i, f"{max(v[i, j], 0):.0%}" if ok else "too few", ha="center", va="center", weight="bold" if ok else "normal",
                color="white" if ok and v[i, j] > 0.45 else INK if ok else MUTED)
    ax.set_xticks(range(len(cols)), cols)
    ax.set_yticks(range(len(t)), t.index)
    ax.set_xlabel("Discount")
    ax.set_xticks(np.arange(len(cols) + 1) - 0.5, minor=True)
    ax.set_yticks(np.arange(len(t) + 1) - 0.5, minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="both", length=0)
    ax.spines[:].set_visible(False)
    return _finish(fig, ax, "Gross margin a promotion needs just to break even",
                   "After sales taken from sister products. Display and flyer costs are not in the data, so real figures are higher.", name)
