"""The methods must find the right answer on data where the right answer is known."""
import numpy as np
import pandas as pd
import pytest

from promo import causal, elasticity, lift, load
from promo.simulate import TRUTH, simulate


@pytest.fixture(scope="module")
def df(tmp_path_factory):
    con = load.build(simulate(), tmp_path_factory.mktemp("db") / "t.duckdb")
    return lift.add_baseline(load.panel(con))


def test_star_schema_keeps_every_sale(tmp_path):
    raw = simulate(n_stores=6)
    twin = raw["raw_stores"].iloc[[0]].assign(SEG_VALUE_NAME="OTHER")
    raw["raw_stores"] = pd.concat([raw["raw_stores"], twin], ignore_index=True)
    con = load.build(raw, tmp_path / "t.duckdb")
    p = load.panel(con)
    assert len(p) == len(raw["raw_transactions"])          # duplicate store row must not double sales
    assert np.isclose(p["revenue"].sum(), raw["raw_transactions"]["SPEND"].sum())


def test_workbook_reader_ignores_title_rows(tmp_path):
    raw = simulate(n_stores=2, n_weeks=20)
    with pd.ExcelWriter(tmp_path / "x.xlsx") as xl:
        for i, t in enumerate(raw.values()):
            t.to_excel(xl, sheet_name=f"any name {i}", startrow=1, index=False)
    got = load.read_workbook(tmp_path / "x.xlsx")
    assert {k: len(v) for k, v in got.items()} == {k: len(v) for k, v in raw.items()}
    assert len(load.panel(load.build(got, tmp_path / "t.duckdb"))) == len(raw["raw_transactions"])


def test_elasticity(df):
    e = elasticity.by_product(df)
    for m, truth in TRUTH["elasticity"].items():
        assert abs(e.loc[e["manufacturer"] == m, "elasticity"].mean() - truth) < 0.15
    assert abs(e["feature"].mean() - TRUTH["feature"]) < 0.05
    assert abs(e["display"].mean() - TRUTH["display"]) < 0.05


def test_dip(df):
    d = lift.dip_profile(df).set_index("weeks_since")["vs_baseline"]
    assert abs(d[1] - np.expm1(TRUTH["dip"])) < 0.05 and abs(d[2] - np.expm1(TRUTH["dip"])) < 0.05
    assert abs(d[3]) < 0.05 and abs(d[4]) < 0.05


def test_did_matches_truth(df):
    ev = causal.events(df)
    es = causal.event_study(ev).set_index("week")["gap"]
    assert es.loc[-4:-2].abs().max() < 0.05
    s = causal.summary(ev).set_index("mechanic")
    # average price effect (depths 10/20/30% equally likely, two elasticities) plus the mechanic's own uplift
    price = np.mean([el * np.log(1 - d) for el in TRUTH["elasticity"].values() for d in (0.1, 0.2, 0.3)])
    want = {"Price cut only": price, "Display only": price + TRUTH["display"], "Feature only": price + TRUTH["feature"],
            "Feature + display": price + TRUTH["display"] + TRUTH["feature"]}
    for k, v in want.items():
        assert abs(np.log1p(s.loc[k, "did_lift"]) - v) < 0.12, k


def test_cannibalisation_found_only_when_present(df):
    # truth: each calm sister loses 1 - exp(cannibal) of its normal sales while another product is promoted
    p = df[df["promoted"]]
    keys = ["category", "manufacturer", "week_index", "store_id"]
    calm = df[~df["promoted"] & ~(df["weeks_since"] <= 4)].groupby(keys)["baseline"].sum()
    per_promo = calm.reindex(pd.MultiIndex.from_frame(p[keys])).mean() * np.expm1(TRUTH["cannibal"])
    truth = per_promo / p["incremental"].mean()
    c = lift.cannibalisation(df).iloc[0]
    assert c["ci_hi"] < 0 and abs(c["units_per_extra_unit"] / truth - 1) < 0.25
    none = lift.add_baseline(load.panel(load.build(simulate(seed=3, cannibal=False), ":memory:")))
    c = lift.cannibalisation(none).iloc[0]
    assert abs(c["units_per_extra_unit"]) < 0.02


def test_breakeven_margin_by_hand():
    """10 units at $2 becomes 20 at $1.60: revenue +12, extra goods worth 20 at base price, so break-even = 40%."""
    d = pd.DataFrame({"store_id": 1, "upc": 1, "week_index": [1], "mechanic": "Price cut only", "category": "C",
                      "units": 20.0, "price": 1.6, "base_price": 2.0, "depth": .2, "baseline": 10.0, "incremental": 10.0,
                      "promoted": True, "weeks_since": np.nan})
    c = pd.DataFrame({"category": ["All"], "units_per_extra_unit": [0.0]})
    s = lift.scorecard(d, c, boot=10).iloc[0]
    assert np.isclose(s["breakeven_margin"], 0.4) and np.isclose(s["inc_revenue"], 12) and s["profit_pct_at_25%"] < 0


def test_powerbi_totals_match_the_scorecard(df):
    from promo.powerbi import fact_table
    c = lift.cannibalisation(df)
    s = lift.scorecard(df, c, boot=5).set_index("mechanic")
    f = fact_table(df, c)
    f = f[f["promo_mechanic"] != "No promotion"].groupby("promo_mechanic")[["inc_revenue", "dip_value", "cannibal_value", "base_value"]].sum()
    net = f["inc_revenue"] + f["dip_value"].clip(upper=0) + f["cannibal_value"]
    assert np.allclose(net, s.loc[net.index, "net_revenue"], rtol=1e-3, atol=50)


def test_simple_powerbi_table_keeps_the_totals(df):
    from promo.powerbi import fact_table, simple_table
    c = lift.cannibalisation(df)
    f, t = fact_table(df, c), simple_table(df, c)
    for a, b in [("revenue", "Revenue"), ("inc_units", "Extra units"), ("inc_revenue", "Extra revenue"), ("cannibal_value", "Sister value")]:
        assert np.isclose(f[a].sum(), t[b].sum(), rtol=1e-4)
