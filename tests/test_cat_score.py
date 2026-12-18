"""Catalyst score + forecast scorecard (18 Dec 2026)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import cat_score as C  # noqa: E402
import storage  # noqa: E402


def test():
    storage.save_json = lambda *a, **k: None            # no files written by the test
    C._closes = lambda sym: (["2026-06-01", "2026-09-01", "2026-12-18"], [100.0, 110.0, 120.0])
    f = {"quarters": {"t": ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"], "sales": [100, 100, 100, 100, 130],
                      "profit": [10, 10, 10, 10, 15], "eps": [1, 1, 1, 1, 1.5]}, "pe": 30, "profit_growth_3y": 30}
    x = {"items": [{"what": "New plant", "impact_cr": 200, "expected": "2027-03", "since": "2026-09-01", "sign": "+", "source": "filing"},
                   {"what": "Export order", "impact_cr": 60, "expected": "2027-01", "sign": "+"}],
         "stage": "early", "guide_hist": [{"date": "2026-11", "what": "FY27 revenue", "from": 20, "to": 30, "dir": "raised"}],
         "smart_money": {"mf_change_qtr": 1.2}, "rerating": ["Nifty Smallcap 250 entry likely"], "negatives": {}, "date": "2026-12-18"}
    r = C.score("A", f, {"cx": x}, {"surprises": [{"s": "beat"}, {"s": "beat"}]}, "2026-12-18")
    # 260 cr on 430 cr yearly sales = 60% -> 3; 2 due within 6 months + early stage -> 2; raised + 2 beats -> 2
    assert r["parts"] == {"size": 3, "timing": 2, "guidance": 2, "money": 1, "negatives": 1, "priced": 1}, r
    assert r["total"] == 10 and r["priced"]["ret_6m"] == 9.1 and r["priced"]["peg"] == 1, r
    # negatives + priced in
    x2 = dict(x, negatives={"lockin_expiry": "2027-01", "dilution_planned": True}, guide_hist=[{"date": "2026-11", "dir": "cut", "what": "FY27"}])
    C._closes = lambda sym: (["2026-06-01", "2026-07-01", "2026-12-18"], [40.0, 50.0, 120.0])
    r = C.score("A", dict(f, pe=90), {"cx": x2}, {"surprises": [{"s": "miss"}]}, "2026-12-18")
    assert r["parts"]["negatives"] == 0 and r["parts"]["priced"] == 0 and r["parts"]["guidance"] == 0, r
    # forecast log: saved before results, graded after
    log = {}
    C.update_log({"A": dict(f)}, {"A": {"nextq": {"q": "Dec 2026", "sales_g": 25, "profit_g": 40, "eps": 1.4, "date": "2026-12-01"}}}, "2026-12-01", log)
    assert "A|Dec 2026" in log and "actual" not in log["A|Dec 2026"]
    f2 = {"quarters": {"t": f["quarters"]["t"] + ["Dec 2026"], "sales": [100, 100, 100, 100, 130, 128], "profit": [10, 10, 10, 10, 15, 14.5],
                       "eps": [1, 1, 1, 1, 1.5, 1.45]}}
    C.update_log({"A": f2}, {"A": {"nextq": {"q": "Mar 2027", "sales_g": 20}}}, "2027-02-10", log)
    e = log["A|Dec 2026"]
    assert e["actual"]["sales_g"] == 28 and e["actual"]["profit_g"] == 45 and e["claude_grade"]["hit"] and e["surprise"] == "in line", e
    per, tot = C.scorecard(log)
    assert tot["claude"] == [1, 1] and per["A"]["surprises"][0]["q"] == "Dec 2026"
    print("Catalyst score OK")


if __name__ == "__main__":
    test()
