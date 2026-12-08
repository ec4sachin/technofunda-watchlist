"""Weekly Investment study (8 Dec 2026, asked by Sacheen): backtest the Weekly Investment rules and possible
improvements on all stocks of the SP, DT and MR watchlists and on the growth stock list (data/universe/).
Run by .github/workflows/study.yml (needs internet for the full price history). Result: data/weekly_study.json.
Each variant changes ONE thing against today's rules, so you can see what each change does."""
import copy
import json
import sys
import time
from datetime import datetime, timedelta, timezone

import market
import prices
import storage
import strategy
import universe

IST = timezone(timedelta(hours=5, minutes=30))

VARIANTS = {   # name: (module settings, RULES["weekly"] changes, short explanation)
    "current": ({}, {}, "Today's rules"),
    "stop8": ({"W_MAX_RISK": 0.08}, {}, "Stop at most 8% (now 10%)"),
    "stop12": ({"W_MAX_RISK": 0.12}, {}, "Stop at most 12%"),
    "stop15": ({"W_MAX_RISK": 0.15}, {}, "Stop at most 15%"),
    "skip_wide": ({"W_SKIP_WIDE": True}, {}, "No buy when the base-low stop is more than 10% away"),
    "base8": ({"W_BASE_RANGE": 0.08}, {}, "2-week base within 8% (now 10%)"),
    "base15": ({"W_BASE_RANGE": 0.15}, {}, "2-week base within 15%"),
    "base3": ({"W_BASE_CANDLES": 3}, {}, "3-week base (now 2)"),
    "trig_high": ({"W_TRIGGER_ON": "high"}, {}, "Buy 1% above the highest HIGH of the base (now open/close)"),
    "ema10_10": ({"W_EMA10_MAX": 0.10}, {}, "Buy only within 10% of weekly EMA 10 (now 15%)"),
    "ema10_20": ({"W_EMA10_MAX": 0.20}, {}, "Within 20% of weekly EMA 10"),
    "stack_1020": ({"W_STACK": "10>20"}, {}, "EMA 10 > 20 only (no EMA 40)"),
    "stack_e50": ({"W_STACK": "10>20>40>e50"}, {}, "EMA 10 > 20 > 40 > 50"),
    "market": ({"W_MARKET": True}, {}, "No new buys while Smallcap 100 is below its EMA 50"),
    "gap5": ({"W_GAP": 0.05}, {}, "Gap limit 5% (now 3%)"),
    "book50": ({}, {"book": 0.5}, "Book 50% at +30% (now 30%)"),
    "book0": ({}, {"book": 0.0, "target": 9.99}, "No booking at +30% – only the trailing exit"),
    "target20": ({}, {"target": 0.20}, "Book 30% at +20% (now +30%)"),
    "target50": ({}, {"target": 0.50}, "Book 30% at +50%"),
    "trail_close": ({}, {"trail_close": True}, "Rest sells at the weekly close below EMA 10 (now 1% under that week's low)"),
    "trail_e20": ({}, {"trail_ema": "e20"}, "Trail on weekly EMA 20 (now EMA 10)"),
    "trail_always": ({}, {"trail_always": True}, "EMA 10 trailing exit also before the +30% target"),
    "climax_off": ({}, {"climax": None}, "No climax exit"),
    "climax160": ({}, {"climax": ("e10", 1.60, 1.60)}, "Climax at 1.60× EMA 10 (now 1.45×)"),
    "climax135": ({}, {"climax": ("e10", 1.35, 1.35)}, "Climax at 1.35× EMA 10"),
}
COMBOS = {   # second round (8 Dec 2026): the best single changes together
    "current": VARIANTS["current"],
    "c_off_e20": ({}, {"climax": None, "trail_ema": "e20"}, "No climax + trail on EMA 20"),
    "c160_e20": ({}, {"climax": ("e10", 1.60, 1.60), "trail_ema": "e20"}, "Climax 1.60× + trail on EMA 20"),
    "c_off_base3": ({"W_BASE_CANDLES": 3}, {"climax": None}, "No climax + 3-week base"),
    "c_off_e20_base3": ({"W_BASE_CANDLES": 3}, {"climax": None, "trail_ema": "e20"}, "No climax + EMA 20 trail + 3-week base"),
    "c_off_e20_base8": ({"W_BASE_RANGE": 0.08}, {"climax": None, "trail_ema": "e20"}, "No climax + EMA 20 trail + base within 8%"),
    "c_off_e20_mkt": ({"W_MARKET": True}, {"climax": None, "trail_ema": "e20"}, "No climax + EMA 20 trail + Smallcap 100 filter"),
    "c_off_t50": ({}, {"climax": None, "target": 0.50}, "No climax + book 30% at +50%"),
    "c_off_e20_t50": ({}, {"climax": None, "trail_ema": "e20", "target": 0.50}, "No climax + EMA 20 trail + book at +50%"),
    "c_off_e20_book0": ({}, {"climax": None, "trail_ema": "e20", "book": 0.0, "target": 9.99}, "No climax + EMA 20 trail + no booking"),
}
KEYS = ("return_pct", "trades", "win_rate", "max_drawdown_pct", "skipped")


def _watch_charts(today):
    rows = {}
    for L in ("SP", "DT", "MR"):
        for s, r in storage.load_list(L).items():
            rows[s] = r
    tick = {s: prices.yahoo_ticker(s, r.get("yahoo_override", "")) for s, r in rows.items()}
    res = prices.close_and_ema(list(tick.values()), 200)
    charts, names = {}, {}
    for s, tk in tick.items():
        r = res.get(tk)
        if r and len(r) > 3 and r[3]:
            charts[s], names[s] = r[3], rows[s].get("name") or s
    # second try on BSE for the stocks NSE did not give
    bo = {s: f"{rows[s]['bse']}.BO" for s in rows if s not in charts and rows[s].get("bse")}
    if bo:
        res = prices.close_and_ema(list(bo.values()), 200)
        for s, tk in bo.items():
            r = res.get(tk)
            if r and len(r) > 3 and r[3]:
                charts[s], names[s] = r[3], rows[s].get("name") or s
    return charts, names, rows


def run():
    now = datetime.now(IST)
    today = now.strftime("%Y-%m-%d")
    st = next(x for x in storage.load_json("strategies.json", {})["strategies"] if x["id"] == "weekly")
    mood = market.Mood(market.history())
    t0 = time.time()
    w_charts, w_names, rows = _watch_charts(today)
    print(f"Watchlist prices: {len(w_charts)} of {len(rows)} stocks ({time.time() - t0:.0f}s)")
    g_stocks = universe.load_list()
    g_charts, _ = universe.get_charts(g_stocks, span="max")
    g_names = {s: n for s, n, _, _ in g_stocks}
    print(f"Growth list prices: {len(g_charts)} of {len(g_stocks)} stocks ({time.time() - t0:.0f}s)")
    sets = {"watch": (w_charts, w_names), "growth": (g_charts, g_names),
            "all": ({**g_charts, **w_charts}, {**g_names, **w_names})}
    strategy.set_tf(st)
    weekly = {k: strategy.charts_for(st, ch, today) for k, (ch, _) in sets.items()}
    d2 = (now - timedelta(days=730)).strftime("%Y-%m-%d")
    d5 = (now - timedelta(days=5 * 365)).strftime("%Y-%m-%d")
    cap, pct = float(st.get("capital", 1e6)), float(st.get("pct", 10))
    rules0 = copy.deepcopy(strategy.RULES["weekly"])
    out = {"as_of": today, "stocks": {k: len(v) for k, v in weekly.items()}, "variants": {}}
    which = COMBOS if (len(sys.argv) > 1 and sys.argv[1] == "combos") else VARIANTS
    out["set"] = "combos" if which is COMBOS else "single"
    for name, (glob_over, rule_over, why) in which.items():
        g = vars(strategy)
        keep = {k: g[k] for k in glob_over}
        g.update(glob_over)
        strategy.RULES["weekly"] = {**rules0, **rule_over}
        try:
            res = {"why": why}
            for k, (_, names) in sets.items():
                tr = strategy.backtest(st, weekly[k], names, sorted(weekly[k]), mood=mood)
                closed = [t for t in tr if t["status"] == "closed"]
                res[k] = {"last2y": {x: strategy.portfolio(tr, d2, capital=cap, pct=pct, rank=st.get("rank"))[x] for x in KEYS},
                          "last5y": {x: strategy.portfolio(tr, d5, capital=cap, pct=pct, rank=st.get("rank"))[x] for x in KEYS},
                          "by_year": {str(y): strategy.portfolio(tr, f"{y}-01-01", f"{y + 1}-01-01", capital=cap, pct=pct,
                                                                 rank=st.get("rank"))["return_pct"] for y in range(now.year - 9, now.year + 1)},
                          "all_trades": len(closed),
                          "avg_trade_pct": round(sum(t["pnl_pct"] for t in closed) / len(closed), 2) if closed else None,
                          "profit_factor": round(sum(t["pnl"] for t in closed if t["pnl"] > 0) / max(1e-9, -sum(t["pnl"] for t in closed if t["pnl"] < 0)), 2) if closed else None,
                          "win_all": round(sum(1 for t in closed if t["pnl"] > 0) / len(closed) * 100, 1) if closed else None,
                          "stop_share": round(sum(1 for t in closed if any("Stop" in x["reason"] for x in t["exits"])) / len(closed) * 100, 1) if closed else None}
            out["variants"][name] = res
            print(name, {k: (res[k]["last2y"]["return_pct"], res[k]["avg_trade_pct"], res[k]["profit_factor"]) for k in sets}, f"({time.time() - t0:.0f}s)")
        finally:
            g.update(keep)
            strategy.RULES["weekly"] = rules0
    strategy.set_tf(None)
    storage.save_json("weekly_study_combos.json" if which is COMBOS else "weekly_study.json", out)


if __name__ == "__main__":
    sys.exit(run())
