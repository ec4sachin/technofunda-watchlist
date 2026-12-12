"""Feedback loop (12 Dec 2026): per-strategy tuning and the strict pass rules."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import feedback  # noqa: E402
import strategy  # noqa: E402


def test_tune_and_rules():
    st = {"id": "x", "type": "swing", "list": "SP", "tune": {"g": {"MAX_RISK": 0.05, "MARKET_FILTER": True}, "r": {"target": 0.25}}}
    t0, r0 = strategy.MAX_RISK, dict(strategy.RULES["swing"])
    keep = strategy.apply_tune(st)
    assert strategy.MAX_RISK == 0.05 and strategy.MARKET_FILTER and strategy.RULES["swing"]["target"] == 0.25
    strategy.restore_tune(keep)
    assert strategy.MAX_RISK == t0 and not strategy.MARKET_FILTER and strategy.RULES["swing"] == r0
    b = {"trades": 100, "pf": 1.5, "pf_old": 1.6, "pf_new": 1.4, "ret": 100, "dd": 10}
    assert feedback.passes(b, {"trades": 90, "pf": 1.6, "pf_old": 1.7, "pf_new": 1.5, "ret": 120, "dd": 11})[0]
    assert not feedback.passes(b, {"trades": 90, "pf": 1.6, "pf_old": 1.7, "pf_new": 1.3, "ret": 120, "dd": 11})[0]   # worse lately
    assert not feedback.passes(b, {"trades": 50, "pf": 2.0, "pf_old": 2.0, "pf_new": 2.0, "ret": 200, "dd": 5})[0]    # too few trades
    c = feedback.candidates({"id": "x", "type": "swing", "list": "SP"})
    assert any(k[1] == "MAX_RISK" and v == 0.05 for k, _, v in c) and all(v != cur for _, cur, v in c)
    s2 = feedback.with_value({"id": "x", "type": "swing"}, ("s", "gap_pct", 1, 1, 6, ""), 4.0)
    assert s2["gap_pct"] == 4.0


if __name__ == "__main__":
    test_tune_and_rules(); print("Feedback OK")
