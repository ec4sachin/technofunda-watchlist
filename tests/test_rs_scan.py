"""RS scanner (24 Dec 2026)."""
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import rs_scan as R  # noqa: E402


def _days(n, start=100.0, step=0.001):
    d0 = datetime(2025, 9, 1)
    t, c = [], []
    p = start
    for k in range(n):
        d = d0 + timedelta(days=k)
        if d.weekday() >= 5:
            continue
        t.append(d.strftime("%Y-%m-%d"))
        c.append(p)
        p *= 1 + step
    return t, c


def test():
    it, ic = _days(480, 1000, 0.0003)            # index slowly up
    t, c = _days(480, 100, 0.004)                # stock up much faster
    m = R.measure(t, c, it, ic)
    assert m and m["rs12"] > 0 and m["rs52"] > 0 and m["close"] > m["ema200"], m
    assert m["from_high_pct"] == 0 and not R.leader(m), m          # no percentiles yet
    m = dict(m, p12=85, p52=90)
    assert R.leader(m) and R.leader(dict(m, value_cr=0.5)) and not R.leader(dict(m, value_cr=0.49))
    assert not R.leader(dict(m, from_high_pct=31)) and not R.leader(dict(m, p12=84)) and not R.leader(dict(m, p52=89))
    t2, c2 = _days(480, 100, -0.0005)            # stock falling
    m2 = R.measure(t2, c2, it, ic)
    assert m2["rs12"] < 0 and m2["close"] < m2["ema200"]
    assert R.measure(t[-150:], c[-150:], it, ic) is None          # too little history
    # split adjustment: a 1:2 split halves the raw price; series() must undo it
    days = {d: (x, x, x, x, 1000) for d, x in zip(t, c)}
    half = t[len(t) // 2]
    days = {d: tuple(v / 2 if d >= half else v for v in vals[:4]) + (vals[4],) for d, vals in days.items()}
    ts, cs, _, _ = R.series(days)
    assert abs(cs[-1] / cs[0] - c[-1] / c[0]) < 0.01, (cs[-1] / cs[0], c[-1] / c[0])
    assert R._periods("2026-12-24")[0] == "30Jun2026" and R._periods("2027-01-10")[0] == "31Dec2026"
    vals = sorted([1.0, 2.0, 3.0, 4.0, 5.0])
    assert R.percentile(vals, 5.0) == 99 and R.percentile(vals, 1.0) == 1 and R.percentile(vals, 3.0) == 50
    print("RS scanner OK")


if __name__ == "__main__":
    test()
