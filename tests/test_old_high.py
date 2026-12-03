"""Old-high exits (rules A, B, C) – backtest-only switch."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import strategy as stg


class F:
    def __init__(self, rows):
        self.index = [r[0] for r in rows]
        for k, i in (("o", 1), ("h", 2), ("l", 3), ("c", 4), ("e10", 5), ("e20", 6), ("e50", 7)):
            setattr(self, k, np.array([r[i] for r in rows], dtype=float))


def trade(**k):
    t = {"entry": 100.0, "type": "swing", "qty": 10, "remaining": 10, "stop": 94.0, "booked": False, "days": 0,
         "exits": [], "pnl": 0.0, "status": "open", "signal_low": None, "signal_date": None, "symbol": "X", "name": "X", "peak": 100, "id": "x", "strategy": "s", "entry_date": "d0"}
    t.update(k)
    return t


def test_rules_a_b_c():
    stg.OLD_HIGH_EXIT = True
    try:
        t = trade(old_high=112.0)
        t["target"] = stg.target_for(t)
        assert t["target"] == 110.88 and t["oh_target"]                       # A: 1% under the old high
        df = F([("d1", 105, 111, 104, 110, 104, 103, 99), ("d2", 110, 111, 108, 108, 105, 107, 100),
                ("d3", 107, 107, 104, 105, 105, 106, 100), ("d4", 104, 105, 102, 103, 104, 105, 100)])
        out = stg.manage(t, df, 0)
        assert t["booked"] and t["oh_booked"] and "Old high target" in out[0]["reason"]
        stg.manage(t, df, 1); stg.manage(t, df, 2)
        sells = stg.manage(t, df, 3)
        assert t["status"] == "closed" or t["remaining"] == 0                  # C: 2 closes below EMA 20
        t2 = trade(old_high=105.0)
        t2["target"] = stg.target_for(t2)
        df2 = F([("d1", 104, 107, 103, 106, 103, 102, 99), ("d2", 106, 108, 105, 107, 104, 103, 100)])
        stg.manage(t2, df2, 0); stg.manage(t2, df2, 1)
        assert t2["old_high"] is None and t2["booked"] and t2["status"] == "open"   # B: broke out – rest on normal exits
        t3 = trade()
        assert stg.target_for(t3) == 120.0                                     # all-time high: unchanged
    finally:
        stg.OLD_HIGH_EXIT = False


if __name__ == "__main__":
    test_rules_a_b_c(); print("Old high OK")
