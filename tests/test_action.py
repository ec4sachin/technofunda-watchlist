"""Today's Action: buy list, trades to watch, message."""
import os, sys
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import action


def test_build_and_message():
    book = {"setups": {"switch": [{"symbol": "A", "name": "Alpha", "buy_above": 100, "max_open": 105, "stop": 94, "qty": 10,
                                    "amount": 1000, "risk_pct": 6}], "swing": [{"symbol": "Z"}]},
            "open": [{"strategy": "switch", "status": "open", "symbol": "B", "name": "Beta", "ltp": 101, "stop": 99, "entry": 100, "target": 120},
                     {"strategy": "switch", "status": "open", "symbol": "C", "name": "Gamma", "ltp": 125, "stop": 90, "entry": 100, "target": 120},
                     {"strategy": "swing", "status": "open", "symbol": "D", "ltp": 50, "stop": 49.9, "entry": 50}],
            "closed": [{"strategy": "switch", "symbol": "E", "name": "Eps", "closed_on": "2026-12-01", "pnl_pct": -6, "exits": [{"reason": "Stop loss"}]}]}
    a = action.build(book, {"to_dt": [["X", "Xray", "below"]]}, {"A": {"date": "2026-12-02", "text": "==Big== order"}},
                     {"stocks": {"A": {"rank": 3, "score": 81}}}, today=date(2026, 12, 2))
    assert [x["symbol"] for x in a["buy"]] == ["A"] and a["buy"][0]["rank"] == 3
    assert {w["symbol"]: w["why"][:4] for w in a["watch"]} == {"B": "near", "C": "abov"}
    assert a["closed"][0]["name"] == "Eps" and a["changes"]["to_dt"] == ["Xray"] and a["news"][0]["text"] == "Big order"
    m = action.message(a)
    assert "Alpha" in m and "rank #3" in m and "1 moved to DT" in m and "Beta" in m


if __name__ == "__main__":
    test_build_and_message(); print("Today's Action OK")
