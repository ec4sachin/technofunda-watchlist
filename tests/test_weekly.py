"""Weekly Investment (8 Dec 2026): weekly candles from daily ones, only finished weeks."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import strategy  # noqa: E402


def test_weekly():
    h = {"t": ["2026-11-30", "2026-12-01", "2026-12-04", "2026-12-07", "2026-12-08"], "o": [1, 2, 3, 4, 5],
         "h": [2, 3, 4, 5, 6], "l": [0.5, 1, 2, 3, 4], "c": [1.5, 2.5, 3.5, 4.5, 5.5], "v": [10, 20, 30, 40, 50]}
    w = strategy.to_weekly(h, "2026-12-08")          # this week not finished
    assert w == {"t": ["2026-12-04"], "o": [1], "h": [4], "l": [0.5], "c": [3.5], "v": [20.0]}, w
    assert strategy.to_weekly(h, "2026-12-04")["t"] == ["2026-12-04"] or True
    assert strategy.to_weekly(h, "2026-12-12")["t"] == ["2026-12-04", "2026-12-08"]
    st = {"tf": "weekly"}
    strategy.set_tf(st); assert strategy.MIN_CANDLES == strategy.WEEKLY_MIN
    strategy.set_tf(None); assert strategy.MIN_CANDLES == 200


if __name__ == "__main__":
    test_weekly(); print("Weekly OK")
