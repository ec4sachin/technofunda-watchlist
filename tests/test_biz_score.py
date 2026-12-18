"""Business quality score: fixed checklist (18 Dec 2026)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import biz_score as B  # noqa: E402

F = {"roce": 25, "mg_roce_3y_ago": 22, "bz_opm_sd": 2.1, "bz_opm_years": 10, "bz_pricing": 0.5, "bz_sales_down": 1,
     "bz_sales_years": 10, "bz_asset_turn": 2.5, "working_capital_days": 60, "mg_v": 2}
X = {"barriers": ["approvals", "brand", "switching"], "market_rank": 1, "sunrise_pct": 80, "market_growth_pct": 15,
     "market_share_pct": 8, "new_capacity": "2x plant FY28", "tailwinds": ["PLI"], "order_book_years": 2,
     "top_customer_pct": 6, "top5_customers_pct": 20, "segments": [{"name": "A", "pct": 70, "growth": 30}]}


def test():
    r = B.score(F, {"facts": X}, sun=9)
    assert r["total"] == 10 and r["sunrise_eff"] == 7.2 and r["exposure_pct"] == 80, r
    # same sector, but only 20% of revenue in it -> runway loses the sunrise point
    r2 = B.score(F, {"facts": dict(X, sunrise_pct=20)}, sun=9)
    assert r2["sunrise_eff"] == 1.8 and any("0 sunrise exposure" in w for w in r2["why"]["runway"]), r2
    # weak business: cyclical commodity, one big customer, import dependence, no moat
    bad_f = dict(F, roce=9, bz_opm_sd=8, bz_pricing=-6, bz_sales_down=4, bz_asset_turn=0.6, working_capital_days=180)
    bad_x = {"barriers": [], "sunrise_pct": 10, "top_customer_pct": 40, "top5_customers_pct": 75, "commodity_linked": True,
             "segments": [{"name": "Steel", "pct": 95}], "rm_import_dependence": True, "regulatory_risk": True}
    r = B.score(bad_f, {"facts": bad_x}, sun=2)
    assert r["parts"]["moat"] == 0 and r["parts"]["pricing"] == 0 and r["parts"]["risks"] == 0 and r["parts"]["revenue"] == 0, r
    # no note: no total, robot pricing part still shown
    r = B.score(F, None, sun=5)
    assert r["total"] is None and r["parts"]["pricing"] == 2
    out, q = B.build((("SP", {"A": {"name": "A"}, "B": {"name": "B"}}),), {"A": F}, {"A": {"facts": X, "date": "2026-12-18"}},
                     "2026-12-18", {"stocks": {"A": {"score": 9, "rank": 1, "sub": "x", "sector": "y", "name": "z"}}})
    assert [x["symbol"] for x in q] == ["B"] and out["A"]["total"] == 10
    print("Business score OK")


if __name__ == "__main__":
    test()
