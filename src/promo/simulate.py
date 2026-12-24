"""Made-up data in the same layout as the dunnhumby workbook, with known true answers.

Used only to test that the methods recover the truth. Nothing here is a finding.
"""
import numpy as np
import pandas as pd

TRUTH = {
    "elasticity": {"A": -2.5, "B": -1.5},                 # by manufacturer
    "feature": 0.35, "display": 0.60,                     # log uplift on top of the price effect
    "dip": -0.25,                                          # log change in each of the 2 weeks after a promotion
    "cannibal": -0.12,                                     # log change in same-manufacturer products per promoted one
}


def simulate(n_stores=30, n_weeks=156, seed=7, cannibal=True, dip=True) -> dict:
    rng = np.random.default_rng(seed)
    products = pd.DataFrame([
        {"UPC": 1000 + i, "DESCRIPTION": f"{m} {c} {k}", "MANUFACTURER": m, "CATEGORY": c,
         "SUB_CATEGORY": c, "PRODUCT_SIZE": "10 OZ"}
        for i, (c, m, k) in enumerate((c, m, k) for c in ("CEREAL", "PIZZA") for m in ("A", "B") for k in (1, 2, 3))])
    stores = pd.DataFrame({"STORE_ID": np.arange(1, n_stores + 1), "STORE_NAME": [f"S{i}" for i in range(n_stores)],
                           "ADDRESS_CITY_NAME": "X", "ADDRESS_STATE_PROV_CODE": "TX",
                           "SEG_VALUE_NAME": rng.choice(["VALUE", "MAINSTREAM", "UPSCALE"], n_stores)})
    weeks = pd.date_range("2009-01-14", periods=n_weeks, freq="7D")
    P, S, W = len(products), n_stores, n_weeks
    promo = np.zeros((P, S, W), bool)
    for p in range(P):                                     # chain-wide calendar, not every store joins
        for start in range(int(rng.integers(3, 14)), W - 1, 13):
            joins = rng.random(S) < 0.6
            promo[p, joins, start:start + 2] = True
    start_of = promo & ~np.concatenate([np.zeros((P, S, 1), bool), promo[:, :, :-1]], axis=2)
    pick = lambda prob: _hold(rng.random((P, S, W)) < prob, start_of, promo)
    feature, display = pick(0.5), pick(0.5)
    depth = _hold(rng.choice([0.10, 0.20, 0.30], (P, S, W)), start_of, promo).astype(float) * promo
    base = np.round(rng.uniform(2, 6, P)[:, None, None] * (1 + 0.05 * (np.arange(W) > W // 2)), 2) * np.ones((P, S, W))
    price = np.round(base * (1 - depth), 2)
    el = products["MANUFACTURER"].map(TRUTH["elasticity"]).to_numpy()[:, None, None]
    log_mu = (rng.normal(3.4, 0.3, P)[:, None, None] + rng.normal(0, 0.3, S)[None, :, None]
              + 0.10 * np.sin(2 * np.pi * np.arange(W) / 52)[None, None, :]
              + el * np.log(price / base[:, :, :1]) + TRUTH["feature"] * feature + TRUTH["display"] * display)
    if dip:
        ended = np.zeros_like(promo)
        ended[:, :, 1:] |= promo[:, :, :-1]
        ended[:, :, 2:] |= promo[:, :, :-2]
        log_mu += TRUTH["dip"] * (ended & ~promo)
    if cannibal:
        group = products["CATEGORY"] + products["MANUFACTURER"]
        for g in group.unique():
            idx = np.flatnonzero(group == g)
            on = promo[idx].sum(axis=0)
            log_mu[idx] += TRUTH["cannibal"] * (on[None] - promo[idx])
    units = rng.poisson(np.exp(log_mu + rng.normal(0, 0.10, log_mu.shape)))
    p, s, w = (a.ravel() for a in np.indices((P, S, W)))
    tx = pd.DataFrame({"WEEK_END_DATE": weeks[w], "STORE_NUM": stores["STORE_ID"].to_numpy()[s],
                       "UPC": products["UPC"].to_numpy()[p], "UNITS": units.ravel(),
                       "VISITS": units.ravel(), "HHS": units.ravel(), "SPEND": (units * price).ravel().round(2),
                       "PRICE": price.ravel(), "BASE_PRICE": base.ravel(),
                       "FEATURE": feature.ravel().astype(int), "DISPLAY": display.ravel().astype(int),
                       "TPR_ONLY": (promo & ~feature & ~display).ravel().astype(int)})
    return {"raw_stores": stores, "raw_products": products, "raw_transactions": tx[tx["UNITS"] > 0]}


def _hold(draw, start, promo):
    """Keep the value drawn in a promotion's first week for the whole promotion."""
    out = np.zeros(draw.shape, draw.dtype)
    for t in range(draw.shape[2]):
        prev = out[:, :, t - 1] if t else np.zeros(draw.shape[:2], draw.dtype)
        out[:, :, t] = np.where(start[:, :, t], draw[:, :, t], prev) * promo[:, :, t]
    return out
