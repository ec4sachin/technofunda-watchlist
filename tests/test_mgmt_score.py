"""Management score v2: fixed checklist (18 Dec 2026)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import mgmt_score as M  # noqa: E402

GOOD_F = {"profit_growth_5y": 30, "sales_growth_5y": 20, "roce": 25, "mg_roce_3y_ago": 22, "mg_inc_roce": 28,
          "mg_payout_3y": 15, "cfo_to_profit_5y": 1.1, "mg_other_inc_pct": 5, "mg_networth": 1000, "debtor_days": 60,
          "mg_debtor_days_3y_ago": 55, "promoter_holding": 60, "mg_prom_change_3y": 0, "promoter_change_1y": 0, "mg_v": 1}
GOOD_X = {"pledge_pct": 0, "promoter_sold_pct": 0, "dilution_count_3y": 0, "rpt_pct_sales": 2, "pay_pct_profit": 3,
          "kmp_exits_2y": 0, "regulatory": [], "past_bad_cos": [], "rating_trend": "up", "team": "professional",
          "succession": True, "indep_board": True, "concalls": "regular", "segment_data": True, "contingent_cr": 50,
          "acq_record": "none", "walk_record": {"kept": 5, "partly": 1, "missed": 0}}


def test():
    r = M.score(GOOD_F, {"facts": GOOD_X})
    assert r["total"] == 10 and not r["provisional"], r
    # bad promoter: pledge 9%, selling 6%, past failure, RPT 30%, auditor issue, negative cash
    bad_x = dict(GOOD_X, pledge_pct=9, promoter_sold_pct=6, past_bad_cos=["XYZ Ltd went to NCLT 2019"], rpt_pct_sales=30,
                 auditor_issue=True, team="one-man", succession=False, walk_record={"kept": 1, "partly": 0, "missed": 3})
    r = M.score(dict(GOOD_F, cfo_to_profit_5y=-0.3, mg_inc_roce=5, mg_payout_3y=0), {"facts": bad_x})
    assert r["parts"]["integrity"] == 0 and r["parts"]["accounts"] == 0 and r["parts"]["walk"] == 0.5, r
    assert r["parts"]["capital"] == 0 and r["total"] == 2.5, r
    assert any("pledge 9%" in w for w in r["why"]["integrity"])
    # same facts -> same score
    assert M.score(GOOD_F, {"facts": GOOD_X}) == M.score(dict(GOOD_F), {"facts": dict(GOOD_X)})
    # old note: provisional from old parts; robot numbers not read yet -> neutral capital
    r = M.score({"profit_growth_5y": 12, "roce": 14, "cfo_to_profit_5y": 0.9}, {"parts": {"track": 2, "walk": 3, "integrity": 4}})
    assert r["provisional"] and r["parts"]["walk"] == 2 and r["parts"]["integrity"] == 3 and r["parts"]["capital"] == 1, r
    # no note: walk / integrity missing -> no total
    r = M.score(GOOD_F, None)
    assert r["total"] is None and r["parts"]["capability"] == 2
    # stale
    assert M.stale(None, {}, "2026-12-18") == "no note"
    assert M.stale({"parts": {}}, {}, "2026-12-18").startswith("old format")
    n = {"facts": GOOD_X, "date": "2026-12-01", "results_upto": "Sep 2026"}
    assert M.stale(n, {"quarters": {"t": ["Sep 2026"]}}, "2026-12-18") is None
    assert M.stale(n, {"quarters": {"t": ["Dec 2026"]}}, "2027-02-10").startswith("new results")
    assert M.stale(n, {"quarters": {"t": ["Sep 2026"]}}, "2027-05-01").startswith("older than")
    out, q = M.build((("SP", {"A": {"name": "A"}, "B": {"name": "B"}}),), {"A": GOOD_F}, {"A": n}, "2026-12-18")
    assert [x["symbol"] for x in q] == ["B"] and out["A"]["total"] == 10
    # cash tax ratio (24 Dec 2026)
    import fundamentals as fx
    assert fx.cash_tax_ratio({"Mar 2024": -8, "Mar 2025": -9, "Mar 2026": -6}, {"Mar 2024": 10, "Mar 2025": 10, "Mar 2026": 12}) == (0.72, 0.5)
    assert fx.cash_tax_ratio({"Mar 2025": 0, "Mar 2026": 0}, {"Mar 2025": 5, "Mar 2026": 6}) == (None, None)
    assert M.accounts({"cash_tax_3y": 0.45, "cfo_to_profit_5y": 1.0}, {})[0] == 0.5
    assert M.accounts({"cash_tax_3y": 0.95, "cfo_to_profit_5y": 1.0}, {})[0] == 1
    print("Management score v2 OK")


if __name__ == "__main__":
    test()
