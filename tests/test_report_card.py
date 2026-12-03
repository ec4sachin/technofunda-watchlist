"""Paper-trading report card: numbers, chance, verdicts."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import report_card as rc

BT = {"s": {"report": {"win_rate": 40, "profit_factor": 2.0, "avg_return_pct": 4, "trades": 100}, "last2y": {"final": 1.44e6, "capital": 1e6}}}


def book(rets):
    return {"capital": {"s": {"start": 1e6, "equity": 1e6 * (1 + sum(rets) / 1000)}},
            "closed": [{"strategy": "s", "pnl_pct": r, "pnl": r * 1000} for r in rets], "open": []}


def test_numbers_and_verdicts():
    st = {"id": "s", "name": "S", "on": True, "on_since": "2026-11-05", "list": "SP"}
    c = rc.card(st, book([-6] * 6), BT, {}, None, "2026-12-03", {})
    assert c["verdict"] == "early" and c["live"]["win_rate"] == 0 and c["unusual_pct"] == round(0.6 ** 6 * 100, 1)
    assert c["backtest"]["per_year"] == 20.0
    good = rc.card(st, book([10] * 10 + [-5] * 11), BT, {}, None, "2026-12-03", {})
    assert good["verdict"] == "ready" and good["live"]["profit_factor"] == 1.82
    bad = rc.card(st, book([3] * 3 + [-6] * 18), BT, {}, None, "2026-12-03", {})
    assert bad["verdict"] == "bad"


if __name__ == "__main__":
    test_numbers_and_verdicts(); print("Report card OK")
