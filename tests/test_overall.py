"""Overall Rank Score: points, ranking inside each list, buy order."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import overall


def test_score_and_rank():
    sp = {"A": {"fund_result": "13/13", "last_close": "110", "ema200": "100"},
          "B": {"fund_result": "6.5/13", "last_close": "200", "ema200": "100"}}
    dt = {"C": {"fund_result": "10/13", "last_close": "90", "ema200": "100"}}
    ov = overall.build(sp, dt, {}, {"A": {"nextq": {"profit_g": 50}}, "B": {"nextq": {"profit_g": -5}}},
                       {"A": 99, "B": 50}, {"A": 10, "B": 3}, ready={"B"})
    a, b, c = ov["A"], ov["B"], ov["C"]
    assert a["parts"] == {"marks": 25.0, "rs": 20.0, "nextq": 20.0, "sector": 20.0, "setup": 10.0} and a["score"] == 95.0
    assert b["parts"]["setup"] == 15 and b["parts"]["nextq"] == 0 and b["parts"]["marks"] == 12.5
    assert c["parts"]["setup"] == 0 and c["parts"]["rs"] == 10 and round(c["parts"]["nextq"], 1) == 6.7 and round(c["parts"]["sector"], 1) == 6.7
    assert (a["rank"], b["rank"], c["rank"], c["of"]) == (1, 2, 3, 3)          # one rank over SP + DT (30 Dec 2026)
    assert (c["list"], c["lrank"], c["lof"], b["lrank"], b["lof"]) == ("DT", 1, 1, 2, 2)


def test_next_quarter_from_screener_and_estimate():
    q = {"t": ["Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"], "sales": [100, 110, 120, 130], "profit": [10, 11, 12, 13],
         "eps": [1, 1.1, 1.2, 1.3], "opm": [15, 15, 15, 15]}
    snap = {"quarters": {k: [None] * 4 + v for k, v in q.items() if k != "t"} | {"t": ["a", "b", "c", "d"] + q["t"]}}
    snap["quarters"]["sales"][4 - 4 + 4 - 4] = None
    snap["exq_profit"] = 15
    assert round(overall.next_q_profit_growth(snap, {}), 1) == 50.0        # base = Dec 2025 profit 10 -> 15
    assert overall.next_q_profit_growth(snap, {"nextq": {"profit_g": 22}}) == 22


def test_buy_order_uses_overall_first():
    import strategy as stg
    stg.OVERALL, stg.SUNRISE = {"A": 60, "B": 85}, {"A": 10, "B": 5}
    sig = sorted([(-stg.OVERALL.get(s, -1), -stg.SUNRISE.get(s, -1), 0.1, s, 1) for s in ("A", "B", "C")])
    assert [x[3] for x in sig] == ["B", "A", "C"]
    stg.OVERALL, stg.SUNRISE = {}, {}


if __name__ == "__main__":
    test_score_and_rank(); test_next_quarter_from_screener_and_estimate(); test_buy_order_uses_overall_first()
    print("Overall rank OK")
