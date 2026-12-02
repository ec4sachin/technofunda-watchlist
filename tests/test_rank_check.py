"""Monthly rank check: open a month, update prices, close it on the next month."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import rank_check, storage


def test_month_cycle(tmp=None):
    rank_check.storage.save_json = lambda *a, **k: None          # do not touch data files
    sp = {f"S{i}": {"name": f"S{i}", "last_close": "100"} for i in range(50)}
    rank = {"stocks": {f"S{i}": {"rank": i + 1} for i in range(50)}}
    data, closed = rank_check.update(sp, {}, rank, {"t": ["2026-12-01"], "c": [1000]}, "2026-12-01", {"periods": []})
    assert closed is None and len(data["periods"][0]["groups"]["top"]) == 20
    for i in range(20):
        sp[f"S{i}"]["last_close"] = "110"                       # top 20 up 10%
    for i in range(30, 50):
        sp[f"S{i}"]["last_close"] = "95"                        # bottom 20 down 5%
    del sp["S49"]                                               # left the lists: keeps its last price
    data, closed = rank_check.update(sp, {}, rank, {"t": ["2026-12-31"], "c": [1020]}, "2026-12-31", data)
    assert closed is None and data["periods"][0]["groups"]["bottom"][-1]["last"] == 100.0
    data, closed = rank_check.update(sp, {}, rank, {"t": ["2027-01-01"], "c": [1020]}, "2027-01-01", data)
    r = closed["result"]
    assert (r["top"], r["index"]) == (10.0, 2.0) and r["bottom"] == round((19 * -5 + 0) / 20, 2)
    assert data["summary"]["months"] == 1 and data["summary"]["top_beat_bottom"] == 1 and len(data["periods"]) == 2
    assert "beat the bottom 20" in rank_check.message(closed, data["summary"])


if __name__ == "__main__":
    test_month_cycle(); print("Rank check OK")
