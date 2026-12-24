"""MR list (Monthly Removed, 4 Dec 2026): failing stocks go to MR; MR stocks that pass come back to SP / DT."""
import os, sys, tempfile
import yaml
HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src"))
import fundamentals as fx  # noqa: E402
import main  # noqa: E402
import storage  # noqa: E402

CFG = yaml.safe_load(open(os.path.join(HERE, "..", "config", "rules.yaml")))
GROWTH = {"GOOD": 45.0, "BAD": 5.0, "BACKUP": 40.0, "BACKDN": 40.0, "STILL": 3.0}


def test_mr_cycle():
    storage.DATA = tempfile.mkdtemp()
    real = (fx.fetch_metrics, fx.score, fx.passes, fx.completeness, main.prices.close_and_ema)
    fx.fetch_metrics = lambda code, *a, **k: {"_name": code, "_path": "/company/x/consolidated/", "profit_growth_ttm": GROWTH[code]}
    fx.completeness, fx.score, fx.passes = (lambda m: 10), (lambda m, c, **k: (8, 10, [])), (lambda *a: True)
    main.prices.close_and_ema = lambda t, *a, **k: {t[0]: (120.0, 100.0, "d", None) if "BACKUP" in t[0] else (80.0, 100.0, "d", None)}
    try:
        cfg = dict(CFG, monthly_min_rs=0, monthly_min_rs3=0, profit_growth_qtr_exception=0)
        row = lambda c: {"symbol": c, "name": c, "consolidated": "yes", "nse": c}
        sp, dt = {"GOOD": row("GOOD"), "BAD": row("BAD")}, {}
        mr = {c: dict(row(c), mr_reason="old", mr_date="2026-12-01") for c in ("BACKUP", "BACKDN", "STILL")}
        rep, hist = {"removed": [], "unchecked": [], "monthly_pass": 0}, []
        main.monthly(sp, dt, cfg, "2027-01-01", rep, hist, {}, mr=mr)
        assert set(sp) == {"GOOD", "BACKUP"} and set(dt) == {"BACKDN"}, (sp.keys(), dt.keys())
        assert set(mr) == {"BAD", "STILL"} and mr["BAD"]["mr_date"] == "2027-01-01" and "TTM profit growth 5%" in mr["BAD"]["mr_reason"]
        assert "TTM profit growth 3%" in mr["STILL"]["mr_reason"] and mr["STILL"]["mr_checked"] == "2027-01-01"
        assert {s for s, _, _ in rep["mr_back"]} == {"BACKUP", "BACKDN"} and sp["BACKUP"]["mr_reason"] == ""
        assert any(h["action"] == "SP -> MR" and h["symbol"] == "BAD" for h in hist)
        assert any(h["action"] == "MR -> SP" and h["symbol"] == "BACKUP" for h in hist)
    finally:
        fx.fetch_metrics, fx.score, fx.passes, fx.completeness, main.prices.close_and_ema = real


if __name__ == "__main__":
    test_mr_cycle(); print("MR OK")


def test_delivered_beats_low_guidance():
    cfg = dict(CFG, monthly_min_revenue_guidance=20)
    assert main._delivered({"sales_growth_ttm": 24.0}, cfg)
    assert not main._delivered({"sales_growth_ttm": 15.0}, cfg)
    assert not main._delivered({}, cfg)


if __name__ == "__main__":
    test_delivered_beats_low_guidance(); print("delivered OK")


def test_guided_high_beats_slow_profit():
    import main
    cats = {"X": {"guide": {"rev": {"fy": "FY28", "pct": [25, 30]}}}, "Y": {"guide": {"rev": {"fy": "FY28", "pct": [20]}}}}
    cfg = {"monthly_min_revenue_guidance": 20}
    assert main._guided_high("X", {}, cfg, cats)
    assert not main._guided_high("Y", {}, cfg, cats)      # exactly 20% is not "more than 20%"
    assert not main._guided_high("Z", {}, cfg, cats)      # no guidance


if __name__ == "__main__":
    test_guided_high_beats_slow_profit()
    print("guided_high ok")


def test_low_cash_tax():
    import main
    cfg = {"min_cash_tax_ratio": 0.6}
    assert main._low_cash_tax({"cash_tax_3y": 0.45}, cfg)
    assert main._low_cash_tax({"cash_tax_3y": 0.6}, cfg)          # must be ABOVE 0.6
    assert main._low_cash_tax({"cash_tax_3y": 0.61}, cfg) is None
    assert main._low_cash_tax({}, cfg) is None                     # not known = not judged
    assert main._low_cash_tax({"cash_tax_3y": 0.1}, {"min_cash_tax_ratio": 0}) is None


if __name__ == "__main__":
    test_low_cash_tax()
    print("cash tax rule ok")
