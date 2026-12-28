"""RS Smart Switch backtest (28 Dec 2026, Sacheen): Smart Switch entry / exit rules on the stocks of the RS list.

The RS list is rebuilt for EVERY past day with the same rules as the live RS tab (src/rs_scan.py): today's smallcaps
(AMFI list, rank 251+, average market cap Rs 500 cr+), 12-week return percentile >= 80 and 52-week percentile >= 85 among
them, within 30% of the 52-week high, above the 200-day EMA, traded value >= Rs 0.5 cr a day. A trade may start only from
a setup on a day the stock was in that day's list.
Prices: BSE daily price files (raw, split / bonus gaps adjusted), about 4.5 years.
Caution: the smallcap list is TODAY's (stocks that grew into smallcaps), so results are a bit optimistic.
Variants: position size, market-based size, "sell when the stock leaves the RS list", stricter list.
Usage: python src/rs_study.py   ->  data/rs_study.json"""
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import requests

import bhav
import market
import prices
import rs_scan
import storage
import strategy
import universe
from size_study2 import risk

DAYS_BACK = 1700          # calendar days of BSE files (~4.6 years)
DAY_DIR = "rs_study_days"  # not committed (only data/rs_study.json is saved)


def leaders_by_day(closes, highs, vals, p12=80, p52=85, from_high=30.0, min_val=0.5):
    """DataFrames (date x code) -> {date: set(codes in the RS list that day)}."""
    r12 = closes / closes.shift(60) - 1           # 12 weeks ~ 60 sessions
    r52 = closes / closes.shift(250) - 1          # 52 weeks ~ 250 sessions
    pr12 = (r12.rank(axis=1, pct=True) * 98 + 1)
    pr52 = (r52.rank(axis=1, pct=True) * 98 + 1)
    ema = closes.ewm(span=200, adjust=False, min_periods=200).mean()
    hi = highs.rolling(250, min_periods=200).max()
    fh = (1 - closes / hi) * 100
    v20 = vals.rolling(20, min_periods=10).mean()
    ok = (pr12 >= p12) & (pr52 >= p52) & (closes > ema) & (fh <= from_high) & (v20 >= min_val) & r52.notna()
    out = {}
    for d, row in ok.iterrows():
        s = set(row.index[row.values])
        if s:
            out[d] = s
    return out


def load_data():
    """Prices of today's smallcaps (BSE day files) -> (today, charts, names, closes, highs, values). Also used by the
    monthly feedback loop of the RS strategies (src/feedback.py, 28 Dec 2026)."""
    today = datetime.now(prices.IST).strftime("%Y-%m-%d")
    s = requests.Session()
    am = rs_scan.amfi_list(today, s)
    small = rs_scan.smallcaps(am)
    ex = bhav.Exchange("BSE", bhav.BSE_URLS, s)
    now = datetime.now(prices.IST).replace(tzinfo=None)
    rows = None
    for k in range(1, 8):
        d = now - timedelta(days=k)
        if d.weekday() < 5:
            rows = ex.day(d)
            if rows:
                break
    by_isin = {r["isin"]: r for r in rows if r.get("isin") and str(r.get("code", "")).isdigit()}
    want = {by_isin[x["isin"]]["code"]: x for x in small if x["isin"] in by_isin}
    print("smallcaps", len(small), "on BSE", len(want), flush=True)
    days = universe._bse_days(sorted(want), s, limit=2000, day_dir=DAY_DIR, days_back=DAYS_BACK)
    charts, cl, hi, va = {}, {}, {}, {}
    for code, dd in days.items():
        ds = sorted(dd)
        rr = [list(dd[d]) for d in ds]
        universe._raw_adjust(rr)
        if len(rr) < 260:
            continue
        o, h, l, c, v = (list(z) for z in zip(*rr))
        charts[code] = {"t": ds, "o": o, "h": h, "l": l, "c": c, "v": v}
        cl[code] = pd.Series(c, index=ds)
        hi[code] = pd.Series([max(a, b) for a, b in zip(h, c)], index=ds)
        va[code] = pd.Series([a * b / 1e7 for a, b in zip(c, v)], index=ds)
    closes, highs, vals = pd.DataFrame(cl).sort_index(), pd.DataFrame(hi).sort_index(), pd.DataFrame(va).sort_index()
    print("stocks with prices", len(charts), "days", len(closes), closes.index[0], closes.index[-1], flush=True)
    names = {c: want[c]["name"] for c in charts}
    return today, charts, names, closes, highs, vals


def run(which="v1"):
    today, charts, names, closes, highs, vals = load_data()
    mood = market.Mood(market.history())
    cfg = storage.load_json("strategies.json", {})
    base = next(x for x in cfg["strategies"] if x["id"] == "switch")
    lists = {"80/85": leaders_by_day(closes, highs, vals), "85/90": leaders_by_day(closes, highs, vals, 85, 90)}
    for k, v in lists.items():
        print("list", k, "avg stocks/day", round(np.mean([len(x) for x in v.values()]), 1), flush=True)
    if which in ("v2", "v2b"):
        return run_v2(today, charts, names, closes, highs, vals, mood, base, first_of(closes), which)
    variants = [("base", "80/85", 10, None, False), ("size_8", "80/85", 8, None, False), ("size_12", "80/85", 12, None, False),
                ("fall10_x075", "80/85", 10, {"weak": "fall_10pct", "mult": 0.75}, False),
                ("below50_stop", "80/85", 10, {"weak": "below_ema50", "mult": 0}, False),
                ("leave_exit", "80/85", 10, None, True), ("strict_85_90", "85/90", 10, None, False),
                ("below50_strict", "85/90", 10, {"weak": "below_ema50", "mult": 0}, False),
                ("below50_leave", "80/85", 10, {"weak": "below_ema50", "mult": 0}, True),
                ("below50_size12", "80/85", 12, {"weak": "below_ema50", "mult": 0}, False),
                ("below50_size8", "80/85", 8, {"weak": "below_ema50", "mult": 0}, False)]
    first = closes.index[260] if len(closes) > 260 else closes.index[0]
    out = {"as_of": today, "stocks": len(charts), "from": first, "to": closes.index[-1],
           "avg_list": {k: round(np.mean([len(x) for d, x in v.items() if d >= first]), 1) for k, v in lists.items()},
           "variants": {}}
    for vid, lk, pct, rule, leave in variants:
        L = lists[lk]
        strategy.ALLOW = lambda sym, day, L=L: sym in L.get(day, ())
        strategy.LEAVE_EXIT = (lambda sym, day, L=L: day in L and sym not in L[day]) if leave else None
        st = dict(base, id="rs_switch", list="RS", pct=pct)
        st.pop("size_rule", None)
        if rule:
            st["size_rule"] = rule
        strategy.SIZE_FN = strategy.size_fn_of(st, mood)
        try:
            tr = strategy.backtest(st, charts, names, sorted(charts), mood=mood)
        finally:
            strategy.ALLOW = strategy.LEAVE_EXIT = None
        tr = [t for t in tr if t["entry_date"] >= first]
        kw = dict(capital=1e6, pct=pct, rank=st.get("rank"), pause_dd=strategy.PAUSE_DD, mood=mood, size_fn=strategy.size_fn_of(st, mood))
        full = strategy.portfolio(tr, first, **kw)
        two = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=730)).strftime("%Y-%m-%d")
        last2 = strategy.portfolio(tr, max(first, two), **kw)
        years = {}
        for y in range(int(first[:4]), int(today[:4]) + 1):
            p = strategy.portfolio(tr, max(first, f"{y}-01-01"), f"{y + 1}-01-01", **kw)
            if p["trades"]:
                years[str(y)] = {"ret": p["return_pct"], "dd": p["max_drawdown_pct"], "trades": p["trades"]}
        cl_ = [t for t in tr if t["status"] == "closed"]
        out["variants"][vid] = {"list": lk, "pct": pct, "size_rule": rule, "leave_exit": leave,
                                "full": risk(full, first, today), "final": round(full.get("final", 0)),
                                "trades": full["trades"], "skipped": full["skipped"], "win_rate": full.get("win_rate"),
                                "last2y": {"ret": last2["return_pct"], "dd": last2["max_drawdown_pct"], "trades": last2["trades"]},
                                "years": years, "avg_pct": round(sum(t["pnl_pct"] for t in cl_) / len(cl_), 2) if cl_ else None}
        print(vid, out["variants"][vid]["full"], out["variants"][vid]["last2y"], flush=True)
        storage.save_json("rs_study.json", out)
    # benchmark: Smart Switch on the SP list, same period (from the daily backtest file)
    out["benchmark"] = {k: (storage.load_json("strategy_backtest.json", {}).get(k) or {}).get("last2y") for k in ("switch",)}
    storage.save_json("rs_study.json", out)


def first_of(closes):
    return closes.index[260] if len(closes) > 260 else closes.index[0]


def run_v2(today, charts, names, closes, highs, vals, mood, base, first, which_v="v2"):
    """Second round (28 Dec 2026): ideas on top of the version in use (list 85 / 90 + no new buys below EMA 50, 10%)."""
    L85 = leaders_by_day(closes, highs, vals, 85, 90)
    L80 = leaders_by_day(closes, highs, vals, 80, 85)
    L90 = leaders_by_day(closes, highs, vals, 90, 95)
    L85v1 = leaders_by_day(closes, highs, vals, 85, 90, min_val=1.0)
    breadth = {d: len(v) for d, v in L80.items()}
    use = {"type": "switch", "pct": 10, "size_rule": {"weak": "below_ema50", "mult": 0}, "rank": "low_risk"}
    V = [("in_use", {}, L85, None),
         ("rank_strength", {"rank": "strength"}, L85, None), ("rank_near_high", {"rank": "near_high"}, L85, None),
         ("rank_tight", {"rank": "tight"}, L85, None), ("rank_volume", {"rank": "volume"}, L85, None),
         ("positional_exits", {"type": "positional"}, L85, None), ("swing_exits", {"type": "swing"}, L85, None),
         ("base_8pct", {"tune": {"g": {"BASE_RANGE": 0.08}}}, L85, None), ("stop_8pct", {"tune": {"g": {"MAX_RISK": 0.08}}}, L85, None),
         ("no_addon", {"_addon": False}, L85, None),
         ("breadth_40", {}, L85, 40), ("breadth_60", {}, L85, 60),
         ("list_90_95", {}, L90, None), ("liquid_1cr", {}, L85v1, None),
         ("size_12", {"pct": 12}, L85, None), ("size_15", {"pct": 15}, L85, None), ("list_80_85", {}, L80, None)]
    if which_v == "v2b":   # round 2b: fixed tune variants + combinations of the best single ideas
        V = [("in_use", {}, L85, None),
             ("base_8pct", {"tune": {"g": {"BASE_RANGE": 0.08}}}, L85, None), ("stop_8pct", {"tune": {"g": {"MAX_RISK": 0.08}}}, L85, None),
             ("pos_breadth60", {"type": "positional"}, L85, 60), ("pos_breadth60_nearhigh", {"type": "positional", "rank": "near_high"}, L85, 60),
             ("switch_breadth60_nearhigh", {"rank": "near_high"}, L85, 60), ("pos_breadth60_size12", {"type": "positional", "pct": 12}, L85, 60),
             ("list90_size15", {"pct": 15}, L90, None), ("list90_size15_breadth60", {"pct": 15}, L90, 60),
             ("pos_list90_size15", {"type": "positional", "pct": 15}, L90, None), ("breadth_50", {}, L85, 50), ("breadth_70", {}, L85, 70)]
    out = {"as_of": today, "round": 2, "stocks": len(charts), "from": first, "to": closes.index[-1],
           "breadth_avg": round(float(np.mean(list(breadth.values()))), 1), "variants": {}}
    for vid, ch, L, bmin in V:
        st = dict(base, id="rs_switch", list="RS", **use)
        st.pop("tune", None)
        for k, v in ch.items():
            if not k.startswith("_"):
                st[k] = v
        add_keep = strategy.ADD_ON
        if "_addon" in ch:
            strategy.ADD_ON = ch["_addon"]
        strategy.ALLOW = (lambda sym, day, L=L, b=bmin: sym in L.get(day, ()) and (b is None or breadth.get(day, 0) >= b))
        keep = strategy.apply_tune(st)
        strategy.SIZE_FN = strategy.size_fn_of(st, mood)
        try:
            tr = strategy.backtest(st, charts, names, sorted(charts), mood=mood)
        finally:
            strategy.ALLOW = None
            strategy.restore_tune(keep)
            strategy.ADD_ON = add_keep
        tr = [t for t in tr if t["entry_date"] >= first]
        kw = dict(capital=1e6, pct=st["pct"], rank=st.get("rank"), pause_dd=strategy.PAUSE_DD, mood=mood, size_fn=strategy.size_fn_of(st, mood))
        full = strategy.portfolio(tr, first, **kw)
        years = {}
        for y in range(int(first[:4]), int(today[:4]) + 1):
            p = strategy.portfolio(tr, max(first, f"{y}-01-01"), f"{y + 1}-01-01", **kw)
            if p["trades"]:
                years[str(y)] = {"ret": p["return_pct"], "dd": p["max_drawdown_pct"], "trades": p["trades"]}
        halves = {}
        for a, b in (("2025-01-01", "2025-07-01"), ("2025-07-01", "2026-01-01"), ("2026-01-01", "2026-07-01"), ("2026-07-01", "2027-01-01")):
            p = strategy.portfolio(tr, max(first, a), b, **kw)
            halves[a[:7]] = p["return_pct"] if p["trades"] else 0.0
        cl_ = [t for t in tr if t["status"] == "closed"]
        out["variants"][vid] = {"change": {k: v for k, v in ch.items()}, "breadth_min": bmin, "full": risk(full, first, today),
                                "trades": full["trades"], "skipped": full["skipped"], "win_rate": full.get("win_rate"),
                                "years": years, "halves": halves,
                                "avg_pct": round(sum(t["pnl_pct"] for t in cl_) / len(cl_), 2) if cl_ else None,
                                "avg_days": round(sum(t.get("hold_days", 0) for t in cl_) / len(cl_), 1) if cl_ else None}
        print(vid, out["variants"][vid]["full"], years, halves, flush=True)
        storage.save_json(f"rs_study{'2b' if which_v == 'v2b' else '2'}.json", out)
    storage.save_json(f"rs_study{'2b' if which_v == 'v2b' else '2'}.json", out)


if __name__ == "__main__":
    import sys
    run(sys.argv[1] if len(sys.argv) > 1 else "v1")
