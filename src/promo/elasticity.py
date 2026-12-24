"""Price elasticity per product: % change in units for a 1% change in price, holding promotion support constant."""
import numpy as np
import pandas as pd

from . import config

TERMS = ["ln_discount", "ln_base", "feature", "display", "feature_x_display"]


def _cluster_cov(X, e, bread, groups):
    codes = pd.factorize(groups)[0]
    k = X.shape[1]
    meat = np.zeros((codes.max() + 1, k))
    np.add.at(meat, codes, X * e[:, None])
    G = len(meat)
    return bread @ (meat.T @ meat) @ bread * G / max(G - 1, 1)


def fit_product(g):
    """Log-log regression with store fixed effects, seasonality, and the after-promotion dip.

    Errors are clustered by store and by week, since stores share promotions and weeks share shocks.
    """
    X = pd.DataFrame({"ln_discount": np.log(g["price"] / g["base_price"]), "ln_base": np.log(g["base_price"]),
                      "feature": g["feature"], "display": g["display"], "feature_x_display": g["feature"] * g["display"]})
    X = X.astype(float)
    for w in range(1, config.DIP_WEEKS + 1):
        X[f"after_{w}"] = (g["weeks_since"] == w).astype(float)
    X["sisters_on_promo"] = g["sisters_on_promo"]
    X = pd.concat([X, pd.get_dummies(g["month"], prefix="m", drop_first=True, dtype=float),
                   pd.get_dummies(g["year"], prefix="y", drop_first=True, dtype=float)], axis=1)
    y = np.log(g["units"])
    X, y = X - X.groupby(g["store_id"]).transform("mean"), y - y.groupby(g["store_id"]).transform("mean")
    X = X.loc[:, X.std() > 1e-6]
    A, b = X.to_numpy(), y.to_numpy()
    bread = np.linalg.pinv(A.T @ A)
    beta = bread @ (A.T @ b)
    e = b - A @ beta
    V = (_cluster_cov(A, e, bread, g["store_id"]) + _cluster_cov(A, e, bread, g["week_index"])
         - _cluster_cov(A, e, bread, g["store_id"].astype(str) + "_" + g["week_index"].astype(str)))
    se = np.sqrt(np.clip(np.diag(V), 0, None))
    out = {"n": len(g), "avg_units": g["units"].mean(), "share_weeks_discounted": (g["depth"] > 0.01).mean()}
    for t in TERMS:
        if t in X.columns:
            i = X.columns.get_loc(t)
            out |= {t: beta[i], f"{t}_lo": beta[i] - 1.96 * se[i], f"{t}_hi": beta[i] + 1.96 * se[i]}
    return out


def by_product(df, min_rows=500):
    """df needs weeks_since (from lift.add_baseline)."""
    d = df.copy()
    grp = d.groupby(["category", "manufacturer", "store_id", "week_index"])["promoted"]
    d["sisters_on_promo"] = (grp.transform("sum") - d["promoted"]).astype(float)
    rows = [{"upc": u, "product": g["product"].iloc[0], "manufacturer": g["manufacturer"].iloc[0],
             "category": g["category"].iloc[0], **fit_product(g)}
            for u, g in d.groupby("upc") if len(g) >= min_rows]
    return pd.DataFrame(rows).rename(columns={"ln_discount": "elasticity", "ln_discount_lo": "elasticity_lo",
                                              "ln_discount_hi": "elasticity_hi"}).sort_values("elasticity")
