"""Feedback loop of every paper strategy (12 Dec 2026, asked by Sacheen: "after a few trades, find the mistakes, solve
them and improve the strategy automatically, so it gives the best results in any market condition").

Runs once a month (1st, 6 PM India time, .github/workflows/feedback.yml), after the monthly review. For each strategy:

1. MISTAKE REPORT - every closed paper trade (and, for a bigger sample, the strategy's backtest trades of the last
   2 years) is checked for these mistakes:
     quick_stop   stopped out within 5 candles (false breakout)
     weak_market  bought while the Smallcap 100 was below its EMA 50
     late_entry   bought far above the EMA (daily: 15%+ above EMA 50, weekly: 15%+ above EMA 10)
     gap_buy      bought above the buy level because the day / week opened with a gap
     gave_back    was +10% or more at its best but closed with a loss
     sold_early   after the last sell the stock went 20%+ higher within 20 candles
     wide_stop    lost more than 7% on the trade
   and its results are split by market condition (Smallcap 100 above / below its EMA 50).
2. FIX SEARCH - only when the strategy closed at least 10 trades since its last review. Each fix changes ONE setting
   one step (stop %, base range, gap limit, buy level, distance from the EMA, Smallcap 100 filter, target, booking, ...).
   Each fix is backtested on 10 years (SP + DT + MR stocks, or the growth list for growth strategies) and KEPT ONLY IF:
   (RS strategies, 28 Dec 2026: backtested on today's smallcaps with the RS list rebuilt for every past day, about 2 years
   from Jan 2025 - so "older years / last 3 years" = first half / second half of that period and "5-year" = whole period)
     - profit factor (money won / money lost) at least 5% better,
     - better in BOTH the older years and the last 3 years (no luck of one period),
     - last-5-year return not lower and biggest fall not more than 2 points worse,
     - at least 60% of the trades are still taken.
   The best fix that passes is applied to data/strategies.json ("tune") - at most one change a month per strategy.
3. SHADOW CHECK - the old settings are kept. 90 days after a change, old and new settings are both run on the days
   since the change (new data the fix was not chosen on). If the new settings did worse, the robot switches back.
Everything is logged in data/feedback.json (shown in the Strategy tab) and sent on Telegram.
"""
import copy
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import market
import storage
import strategy
import telegram
import universe

IST = timezone(timedelta(hours=5, minutes=30))
FILE = "feedback.json"
MIN_NEW_TRADES = 10
MIN_BT_TRADES_RS = 30   # RS strategies: only ~2 years of backtest - no fix search on fewer closed backtest trades
MOOD = None   # Smallcap 100 history (set in run) for the market-based size
RS = None     # RS strategies: {"charts", "names", "closes", "highs", "vals", "first", "mid", "lists", "breadth"} (set in run)
SHADOW_DAYS = 90

MISTAKES = {
    "quick_stop": ("Stopped out within 5 candles (false breakout)", ["BASE_RANGE", "trigger_pct", "MARKET_FILTER", "W_BASE_RANGE", "W_BASE_CANDLES", "W_MARKET"]),
    "weak_market": ("Bought while the Smallcap 100 was below its EMA 50", ["MARKET_FILTER", "W_MARKET"]),
    "late_entry": ("Bought too far above the EMA (15%+)", ["EMA50_MAX", "W_EMA10_MAX"]),
    "gap_buy": ("Bought above the buy level after a gap-up open", ["gap_pct", "W_GAP"]),
    "gave_back": ("Was +10% or more, then closed with a loss", ["target", "book", "MAX_RISK", "W_MAX_RISK"]),
    "sold_early": ("Stock rose 20%+ within 20 candles after the sell", ["target", "book", "trail_ema"]),
    "wide_stop": ("Lost more than 7% on one trade", ["MAX_RISK", "W_MAX_RISK"]),
}

# knob: (kind, name, step or choices, low, high, words)   kind g = module setting, r = exit rule, s = strategy field (in %)
DAILY_KNOBS = [
    ("g", "MAX_RISK", 0.01, 0.04, 0.10, "Stop at most {v:.0%} below the buy price"),
    ("g", "BASE_RANGE", 0.01, 0.04, 0.10, "Tight base: 5-candle range within {v:.0%}"),
    ("s", "gap_pct", 1.0, 1.0, 6.0, "No buy when the open is more than {v:g}% above the base top"),
    ("s", "trigger_pct", 0.5, 0.5, 2.0, "Buy {v:g}% above the base top"),
    ("g", "EMA50_MAX", [None, 0.10, 0.15, 0.20], None, None, "Buy only within {v} of the daily EMA 50"),
    ("g", "MARKET_FILTER", [False, True], None, None, "Smallcap 100 filter: {v}"),
    ("r", "target", 0.05, 0.10, 0.45, "Profit booking at +{v:.0%}"),
    ("r", "book", [0.3, 0.5, 0.7], None, None, "Book {v:.0%} at the target"),
]
RS_KNOBS = [   # RS strategies only (28 Dec 2026). The live RS list is 80 / 85, so the strategy limits cannot go lower.
    ("s", "min_p12", 5, 80, 95, "Buy only RS stocks with a 12-week percentile of at least {v:g}"),
    ("s", "min_p52", 5, 85, 95, "Buy only RS stocks with a 52-week percentile of at least {v:g}"),
    ("s", "min_rs_count", 10, 40, 80, "No new buys when the RS list has fewer than {v:g} stocks"),
]
WEEKLY_KNOBS = [
    ("g", "W_MAX_RISK", 0.02, 0.06, 0.15, "Stop at most {v:.0%} below the buy price"),
    ("g", "W_BASE_RANGE", 0.02, 0.06, 0.16, "Weekly base range within {v:.0%}"),
    ("g", "W_BASE_CANDLES", 1, 2, 5, "Weekly base of {v} candles"),
    ("g", "W_GAP", 0.01, 0.01, 0.06, "No buy when the week opens more than {v:.0%} above the base top"),
    ("g", "W_EMA10_MAX", 0.05, 0.05, 0.25, "Buy only within {v:.0%} of last week's EMA 10"),
    ("g", "W_MARKET", [False, True], None, None, "Smallcap 100 filter: {v}"),
    ("r", "target", 0.10, 0.20, 0.50, "Profit booking at +{v:.0%}"),
    ("r", "book", [0.3, 0.5], None, None, "Book {v:.0%} at the target"),
    ("r", "trail_ema", ["e10", "e20"], None, None, "Trailing exit on weekly {v}"),
]


def now_ist():
    return datetime.now(IST)


# ------------------------------------------------------------------ data
def load_charts(lists=("SP", "DT", "MR")):
    """Daily charts of all SP, DT and MR stocks (Yahoo NSE, then BSE)."""
    import prices
    rows = {}
    for L in lists:
        for s, r in storage.load_list(L).items():
            rows[s] = r
    tick = {s: prices.yahoo_ticker(s, r.get("yahoo_override", "")) for s, r in rows.items()}
    res = prices.close_and_ema(list(tick.values()), 200)
    charts = {}
    for s, tk in tick.items():
        r = res.get(tk)
        if r and len(r) > 3 and r[3]:
            charts[s] = r[3]
    bo = {s: f"{rows[s]['bse']}.BO" for s in rows if s not in charts and rows[s].get("bse")}
    if bo:
        res = prices.close_and_ema(list(bo.values()), 200)
        for s, tk in bo.items():
            r = res.get(tk)
            if r and len(r) > 3 and r[3]:
                charts[s] = r[3]
    return charts, {s: rows[s].get("name") or s for s in charts}


# ------------------------------------------------------------------ settings of a strategy
def knobs_for(st):
    if st.get("type") == "weekly":
        return WEEKLY_KNOBS
    ks = [k for k in DAILY_KNOBS]
    if st.get("type") == "switch":            # Smart Switch borrows Swing / Positional exits: no exit-rule knobs
        ks = [k for k in ks if k[0] != "r"]
    if st.get("list") == "RS":
        ks = [k for k in ks if k[1] != "MARKET_FILTER"]   # RS strategies already stop buying below EMA 50 (size_rule)
        ks += [k for k in RS_KNOBS if k[1] != "min_rs_count" or st.get("min_rs_count")]
    return ks


def current(st, knob):
    kind, name = knob[0], knob[1]
    tn = st.get("tune") or {}
    if kind == "g":
        return (tn.get("g") or {}).get(name, getattr(strategy, name))
    if kind == "r":
        dflt = strategy.RULES.get(st["type"], {}).get(name)
        if dflt is None and name == "book":
            dflt = strategy.BOOK_FRACTION
        if dflt is None and name == "trail_ema":
            dflt = "e10"
        return (tn.get("r") or {}).get(name, dflt)
    if name == "gap_pct":
        g = strategy.gap_of(st)
        return None if g is None else round(g * 100, 2)
    if name == "trigger_pct":
        return round(strategy.trigger_of(st) * 100, 2)
    v = st.get(name)
    return None if v is None else float(v)


def with_value(st, knob, v):
    """A copy of the strategy with one setting changed."""
    s2 = copy.deepcopy(st)
    kind, name = knob[0], knob[1]
    if kind == "s":
        s2[name] = v
    else:
        s2.setdefault("tune", {}).setdefault(kind, {})[name] = v
    return s2


def candidates(st):
    out = []
    for knob in knobs_for(st):
        kind, name, step, lo, hi, words = knob
        cur = current(st, knob)
        if isinstance(step, list):
            vals = [v for v in step if v != cur]
        else:
            if cur is None:
                continue
            vals = [round(cur - step, 4), round(cur + step, 4)]
            vals = [v for v in vals if lo - 1e-9 <= v <= hi + 1e-9]
            if name == "W_BASE_CANDLES":
                vals = [int(v) for v in vals]
        for v in vals:
            out.append((knob, cur, v))
    return out


def describe(knob, v):
    words = knob[5]
    if knob[1] == "EMA50_MAX":
        return "No limit on distance from the daily EMA 50" if v is None else words.format(v=f"{v:.0%}")
    if knob[1] in ("MARKET_FILTER", "W_MARKET"):
        return "Smallcap 100 filter ON (no new buys while it is below its EMA 50)" if v else "Smallcap 100 filter OFF"
    if knob[1] == "trail_ema":
        return f"Trailing exit on the weekly EMA {v[1:]}"
    try:
        return words.format(v=v)
    except Exception:
        return f"{knob[1]} = {v}"


# ------------------------------------------------------------------ backtest and its numbers
def _rs_list(p12, p52):
    import rs_study
    k = (float(p12), float(p52))
    if k not in RS["lists"]:
        RS["lists"][k] = rs_study.leaders_by_day(RS["closes"], RS["highs"], RS["vals"], *k)
    return RS["lists"][k]


def run_bt_rs(st, mood):
    """RS strategy backtest: a trade may start only on a day the stock was in that day's RS list (its own limits) and,
    with min_rs_count, only when that day's 80 / 85 RS list had enough stocks (market breadth)."""
    L = _rs_list(st.get("min_p12", 80), st.get("min_p52", 85))
    bmin, br = st.get("min_rs_count"), RS["breadth"]
    strategy.ALLOW = lambda sym, day: sym in L.get(day, ()) and (not bmin or br.get(day, 0) >= float(bmin))
    keep = strategy.apply_tune(st)
    size_keep = strategy.SIZE_FN
    strategy.SIZE_FN = strategy.size_fn_of(st, mood)
    try:
        tr = strategy.backtest(st, RS["charts"], RS["names"], sorted(RS["charts"]), mood=mood)
    finally:
        strategy.ALLOW = None
        strategy.SIZE_FN = size_keep
        strategy.restore_tune(keep)
    return [t for t in tr if t["entry_date"] >= RS["first"]]


def run_bt(st, charts, names, mood, today):
    if st.get("list") == "RS":
        return run_bt_rs(st, mood)
    strategy.set_tf(st)
    keep = strategy.apply_tune(st)
    try:
        ch = strategy.charts_for(st, charts, today)
        return strategy.backtest(st, ch, names, sorted(ch), mood=mood)
    finally:
        strategy.set_tf(None)
        strategy.restore_tune(keep)


def _pf(cl):
    w = sum(t["pnl"] for t in cl if t["pnl"] > 0)
    l = -sum(t["pnl"] for t in cl if t["pnl"] < 0)
    return round(w / l, 3) if l > 0 else (9.99 if w > 0 else 0.0)


def metrics(trades, st, today, since=None):
    cut = (datetime.fromisoformat(today) - timedelta(days=3 * 365)).strftime("%Y-%m-%d")
    d5 = (datetime.fromisoformat(today) - timedelta(days=5 * 365)).strftime("%Y-%m-%d")
    if st.get("list") == "RS":            # only ~2 years of RS data: halves of the period, return of the whole period
        cut, d5 = RS["mid"], RS["first"]
    cl = [t for t in trades if t["status"] == "closed" and (since is None or t["entry_date"] >= since)]
    old, new = [t for t in cl if t["entry_date"] < cut], [t for t in cl if t["entry_date"] >= cut]
    cap, pct = float(st.get("capital", 1e6)), float(st.get("pct", 10))
    pf5 = strategy.portfolio(trades, since or d5, capital=cap, pct=pct, rank=st.get("rank"),
                             size_fn=strategy.size_fn_of(st, MOOD))   # market-based size of the strategy (14 Dec 2026)
    return {"trades": len(cl), "pf": _pf(cl), "pf_old": _pf(old), "pf_new": _pf(new),
            "avg": round(sum(t["pnl_pct"] for t in cl) / len(cl), 2) if cl else 0.0,
            "win": round(sum(1 for t in cl if t["pnl"] > 0) / len(cl) * 100, 1) if cl else 0.0,
            "ret": pf5["return_pct"], "dd": pf5["max_drawdown_pct"], **({"span": "rs"} if st.get("list") == "RS" else {})}


def passes(b, c):
    why = []
    if c["trades"] < 0.6 * b["trades"]:
        why.append("too few trades left")
    if c["pf"] < b["pf"] * 1.05:
        why.append("profit factor not 5% better")
    if c["pf_old"] < b["pf_old"] or c["pf_new"] < b["pf_new"]:
        why.append("not better in both the older years and the last 3 years")
    if c["ret"] < b["ret"]:
        why.append("5-year return lower" if b.get("span") != "rs" else "2-year return lower")
    if c["dd"] > b["dd"] + 2:
        why.append("biggest fall worse")
    return not why, why


# ------------------------------------------------------------------ mistakes
def _frame_of(charts, sym, cache={}):
    if sym not in cache:
        cache[sym] = strategy._frame(charts.get(sym)) if charts.get(sym) else None
    return cache[sym]


def mistakes_of(t, charts, mood, weekly=False):
    """Mistake tags of one closed trade."""
    tags = []
    pnl = t.get("pnl_pct") if t.get("pnl_pct") is not None else (t["pnl"] / max(1, t.get("money") or 1) * 100)
    last_reason = (t.get("exits") or [{}])[-1].get("reason", "")
    if pnl < 0 and "Stop" in last_reason and (t.get("days") or 99) <= 5:
        tags.append("quick_stop")
    m = mood.on(t["entry_date"]) if mood else None
    if m is not None and not m[0]:
        tags.append("weak_market")
    if pnl < -7:
        tags.append("wide_stop")
    plan = t.get("plan") or {}
    res = plan.get("resistance")
    if res and t.get("entry") and t["entry"] > res * 1.025 and not weekly:
        tags.append("gap_buy")
    df = _frame_of(charts, t["symbol"])
    if df is not None:
        idx = list(df.index)
        try:
            i0 = next(i for i, d in enumerate(idx) if d >= t["entry_date"])
            end = t.get("closed_on") or idx[-1]
            i1 = max(i for i, d in enumerate(idx) if d <= end)
            e50 = float(df.e50[i0 - 1]) if i0 > 0 else None
            if not weekly and e50 and t["entry"] > e50 * 1.15:
                tags.append("late_entry")
            import numpy as np
            hh = np.asarray(df.h[i0:i1 + 1], dtype=float)
            best = float(np.nanmax(hh)) if np.isfinite(hh).any() else float(np.nanmax(np.asarray(df.c[i0:i1 + 1], dtype=float)))
            if best >= t["entry"] * 1.10 and pnl < 0:
                tags.append("gave_back")
            last_px = (t.get("exits") or [{}])[-1].get("price")
            after = np.asarray(df.c[i1 + 1:i1 + 21], dtype=float)
            if last_px and len(after) and float(np.nanmax(after)) >= last_px * 1.20:
                tags.append("sold_early")
        except (StopIteration, ValueError):
            pass
    return tags


def mistake_report(trades, charts, mood, weekly=False):
    cl = [t for t in trades if t.get("status") == "closed"]
    losses = [t for t in cl if t["pnl"] < 0]
    cnt = {k: 0 for k in MISTAKES}
    for t in cl:
        for k in mistakes_of(t, charts, mood, weekly):
            cnt[k] += 1
    reg = {"up": [], "down": []}
    for t in cl:
        m = mood.on(t["entry_date"]) if mood else None
        if m is not None:
            reg["up" if m[0] else "down"].append(t)
    rg = {k: {"trades": len(v), "win": round(sum(1 for t in v if t["pnl"] > 0) / len(v) * 100, 1) if v else None,
              "avg": round(sum(t.get("pnl_pct", 0) for t in v) / len(v), 2) if v else None, "pf": _pf(v)} for k, v in reg.items()}
    return {"closed": len(cl), "losses": len(losses), "count": cnt, "market": rg}


# ------------------------------------------------------------------ the loop
def review(st, book, charts, names, mood, today, state, msgs):
    sid = st["id"]
    weekly = strategy.is_weekly(st)
    live = [t for t in book.get("closed") or [] if t["strategy"] == sid]
    last = state.get("last_review") or ""
    new_closed = [t for t in live if (t.get("closed_on") or "") > last]
    t0 = time.time()
    base_tr = run_bt(st, charts, names, mood, today)
    d2 = (datetime.fromisoformat(today) - timedelta(days=730)).strftime("%Y-%m-%d")
    rec = {"date": today, "name": st.get("name", sid), "live": mistake_report(live, charts, mood, weekly),
           "backtest2y": mistake_report([t for t in base_tr if t["entry_date"] >= d2], charts, mood, weekly),
           "new_closed": len(new_closed), "settings": {k[1]: current(st, k) for k in knobs_for(st)}}
    base = metrics(base_tr, st, today)
    rec["baseline"] = base
    # 1. shadow check of the last change
    pend = state.get("pending")
    if pend:
        age = (datetime.fromisoformat(today) - datetime.fromisoformat(pend["date"])).days
        if age >= SHADOW_DAYS:
            old_st = copy.deepcopy(st)
            for k, v in pend["old"].items():
                knob = next((x for x in knobs_for(st) if x[1] == k), None)
                if knob:
                    old_st = with_value(old_st, knob, v)
                elif v is None:          # a strategy field that did not exist before (e.g. size_rule, 14 Dec 2026)
                    old_st.pop(k, None)
                else:
                    old_st[k] = v
            n_new = metrics(base_tr, st, today, since=pend["date"])
            n_old = metrics(run_bt(old_st, charts, names, mood, today), old_st, today, since=pend["date"])
            ok = n_new["ret"] >= n_old["ret"] - 1.0
            pend.update(checked=today, new_result=n_new, old_result=n_old, kept=ok)
            state.setdefault("history", []).append({"date": today, "event": "kept" if ok else "reverted", **pend})
            if ok:
                msgs.append(f"✅ <b>{st['name']}</b>: the change of {pend['date']} ({pend['what']}) did better than the old rules "
                            f"since then ({n_new['ret']:+.1f}% vs {n_old['ret']:+.1f}%) – kept.")
            else:
                st.clear()
                st.update(old_st)
                msgs.append(f"↩️ <b>{st['name']}</b>: the change of {pend['date']} ({pend['what']}) did worse than the old rules "
                            f"({n_new['ret']:+.1f}% vs {n_old['ret']:+.1f}%) – switched back.")
            state["pending"] = None
            pend = None
        else:
            rec["status"] = f"Waiting for the shadow check of the last change ({SHADOW_DAYS - age} days left)"
    # 2. fix search
    if pend:
        pass
    elif len(new_closed) < MIN_NEW_TRADES:
        rec["status"] = f"Waiting for more trades: {len(new_closed)} of {MIN_NEW_TRADES} closed since the last review"
    elif st.get("list") == "RS" and base["trades"] < MIN_BT_TRADES_RS:
        rec["status"] = f"No change: only {base['trades']} closed backtest trades (at least {MIN_BT_TRADES_RS} needed)"
        state["last_review"] = today
    else:
        tested, best = [], None
        for knob, cur, v in candidates(st):
            s2 = with_value(st, knob, v)
            m = metrics(run_bt(s2, charts, names, mood, today), s2, today)
            ok, why = passes(base, m)
            row = {"knob": knob[1], "from": cur, "to": v, "what": describe(knob, v), "result": m, "pass": ok, "why_not": why,
                   "fixes": [k for k, (_, ks) in MISTAKES.items() if knob[1] in ks]}
            tested.append(row)
            if ok and (best is None or m["pf"] > best["result"]["pf"]):
                best = row
        rec["tested"] = tested
        if best:
            knob = next(x for x in knobs_for(st) if x[1] == best["knob"])
            new_st = with_value(st, knob, best["to"])
            st.clear()
            st.update(new_st)
            state["pending"] = {"date": today, "knob": best["knob"], "what": best["what"], "old": {best["knob"]: best["from"]},
                                "new": {best["knob"]: best["to"]}, "before": base, "after": best["result"]}
            state.setdefault("history", []).append({"date": today, "event": "changed", **state["pending"]})
            rec["status"] = f"Changed: {best['what']}"
            msgs.append(f"🔧 <b>{st['name']}</b>: {best['what']} (was {best['from']}). Backtest: profit factor "
                        f"{base['pf']:.2f} → {best['result']['pf']:.2f}, 5-year return {base['ret']:+.0f}% → {best['result']['ret']:+.0f}%, "
                        f"biggest fall {base['dd']:.0f}% → {best['result']['dd']:.0f}%. Shadow check on "
                        f"{(datetime.fromisoformat(today) + timedelta(days=SHADOW_DAYS)).strftime('%d %b %Y')}.")
        else:
            rec["status"] = "No change: none of the tested fixes passed all the checks"
        state["last_review"] = today
    top = sorted(rec["live"]["count"].items(), key=lambda x: -x[1])[:3]
    rec["top"] = [k for k, n in top if n]
    state["last"] = rec
    print(f"{sid}: {rec['status']} ({time.time() - t0:.0f}s)")
    return rec


def run(force=False):
    today = now_ist().strftime("%Y-%m-%d")
    cfg = storage.load_json("strategies.json", {})
    book = storage.load_json("strategy_trades.json", {})
    fb = storage.load_json(FILE, {})
    states = fb.setdefault("strategies", {})
    global MOOD
    mood = MOOD = market.Mood(market.history())
    sts = [s for s in cfg.get("strategies") or [] if s.get("on") and s.get("type") in strategy.TRADING_TYPES]
    w_charts = w_names = g_charts = g_names = None
    global RS
    if any(s.get("list") == "RS" for s in sts):   # RS strategies (28 Dec 2026): day-by-day RS list, src/rs_study.py
        import rs_study
        _, ch, nm, closes, highs, vals = rs_study.load_data()
        first = rs_study.first_of(closes)
        last = closes.index[-1]
        mid = (datetime.fromisoformat(first) + (datetime.fromisoformat(last) - datetime.fromisoformat(first)) / 2).strftime("%Y-%m-%d")
        RS = {"charts": ch, "names": nm, "closes": closes, "highs": highs, "vals": vals, "first": first, "mid": mid, "lists": {}}
        RS["breadth"] = {d: len(v) for d, v in _rs_list(80, 85).items()}
    msgs = []
    for st in sts:
        if st.get("list") == "RS":
            ch, nm = RS["charts"], RS["names"]
        elif st.get("list") == "GROWTH":
            if g_charts is None:
                g = universe.load_list()
                g_charts, _ = universe.get_charts(g, span="max")
                g_names = {s: n for s, n, _, _ in g}
            ch, nm = g_charts, g_names
        else:
            if w_charts is None:
                w_charts, w_names = load_charts()
            ch, nm = w_charts, w_names
        state = states.setdefault(st["id"], {})
        if force:
            state["last_review"] = ""
        review(st, book, ch, nm, mood, today, state, msgs)
    fb["as_of"] = today
    fb["next"] = "1st of next month, 6 PM"
    storage.save_json(FILE, fb)
    storage.save_json("strategies.json", cfg)
    text = "🔁 <b>Strategy feedback loop</b> – " + now_ist().strftime("%d %b %Y") + "\n"
    for st in sts:
        r = states[st["id"]].get("last") or {}
        tops = ", ".join(MISTAKES[k][0].split(" (")[0].lower() for k in r.get("top") or []) or "none"
        text += f"\n<b>{st['name']}</b>: {r.get('status', '')}\nMain mistakes: {tops}\n"
    if msgs:
        text += "\n" + "\n".join(msgs)
    text += "\n\nDetails: Strategy tab → Feedback loop."
    telegram.send(os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID"), text)


def rs_check():
    """Test run for the RS strategies (28 Dec 2026): mistake report and fix search NOW, without the 10-live-trade wait,
    changing nothing. Result -> data/rs_feedback_check.json (study workflow, set rs_feedback_check)."""
    global MIN_NEW_TRADES, MOOD, RS
    import rs_study
    today = now_ist().strftime("%Y-%m-%d")
    mood = MOOD = market.Mood(market.history())
    _, ch, nm, closes, highs, vals = rs_study.load_data()
    first, last = rs_study.first_of(closes), closes.index[-1]
    mid = (datetime.fromisoformat(first) + (datetime.fromisoformat(last) - datetime.fromisoformat(first)) / 2).strftime("%Y-%m-%d")
    RS = {"charts": ch, "names": nm, "closes": closes, "highs": highs, "vals": vals, "first": first, "mid": mid, "lists": {}}
    RS["breadth"] = {d: len(v) for d, v in _rs_list(80, 85).items()}
    MIN_NEW_TRADES = 0
    cfg = storage.load_json("strategies.json", {})
    out = {"as_of": today, "from": first, "mid": mid, "to": last, "strategies": {}}
    for st in cfg.get("strategies") or []:
        if st.get("list") == "RS" and st.get("on"):
            out["strategies"][st["id"]] = review(copy.deepcopy(st), {}, ch, nm, mood, today, {}, [])
    storage.save_json("rs_feedback_check.json", out)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "rs_check":
        rs_check()
    else:
        run(force=len(sys.argv) > 1 and sys.argv[1] == "force")
