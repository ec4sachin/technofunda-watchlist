"""Financial-year record (8 Dec 2026)."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import fy_record  # noqa: E402
import storage  # noqa: E402


def test_fy():
    storage.DATA = tempfile.mkdtemp()
    assert fy_record.fy_of("2026-11-05") == "2026-27" and fy_record.fy_of("2027-03-31") == "2026-27" and fy_record.fy_of("2027-04-01") == "2027-28"
    cfg = {"strategies": [{"id": "s", "name": "Swing", "on": True, "capital": 1000000}]}
    t = lambda d, c, pct, pnl: {"strategy": "s", "entry_date": d, "status": "closed", "closed_on": c, "pnl_pct": pct, "pnl": pnl,
                                "exits": [{"date": c, "pnl": pnl}]}
    book = {"capital": {"s": {"start": 1000000, "equity": 1100000}},
            "closed": [t("2026-11-05", "2026-12-01", 10, 10000), t("2027-03-01", "2027-04-10", -5, -5000)], "open": []}
    eq = {"s": [["2026-12-01", 1050000], ["2027-03-31", 1080000], ["2027-04-10", 1100000]]}
    d = fy_record.build(cfg, book, {}, "2027-04-20", eq_all=eq, data={})
    y1, y2 = d["strategies"]["s"]["years"]["2026-27"], d["strategies"]["s"]["years"]["2027-28"]
    assert y1["final"] and y1["closed"] == 1 and y1["return_pct"] == 8.0 and y1["open_at_end"] == 1 and y1["booked_pnl"] == 10000, y1
    assert not y2["final"] and y2["start_equity"] == 1080000 and y2["closed"] == 1 and y2["win_rate"] == 0.0, y2
    # a frozen year is never changed again
    book["closed"] = []
    d = fy_record.build(cfg, book, {}, "2027-05-01", eq_all=eq, data=d)
    assert d["strategies"]["s"]["years"]["2026-27"]["closed"] == 1


if __name__ == "__main__":
    test_fy(); print("FY record OK")
