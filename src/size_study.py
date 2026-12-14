"""Market-based position size test (14 Dec 2026, asked by Sacheen): does a smaller size when the Smallcap 100 is below
its EMA 50 lower the biggest falls without cutting returns too much? For every strategy: its 10-year backtest trades
(SP + DT + MR stocks for watchlist strategies, the growth list for growth ones) are replayed with the normal rules
(capital, % per trade, 15% safety pause) and these sizes: same size always / weak market 3/4 / half / no new buys /
strong 1.25× and weak half. Result: data/size_study.json."""
import json
from datetime import datetime, timedelta, timezone

import feedback
import market
import storage
import strategy
import universe

IST = timezone(timedelta(hours=5, minutes=30))
SIZES = [("same", "Same size always (now)", None), ("weak75", "Weak market: 3/4 size", (1, 0.75)),
         ("weak50", "Weak market: half size", (1, 0.5)), ("weak0", "Weak market: no new buys", (1, 0)),
         ("s125w50", "Strong 1.25× / weak half", (1.25, 0.5))]


def run():
    today = datetime.now(IST).strftime("%Y-%m-%d")
    cfg = storage.load_json("strategies.json", {})
    mood = market.Mood(market.history())
    w = g = None
    out = {"as_of": today, "strategies": {}}
    for st in [s for s in cfg.get("strategies") or [] if s.get("on") and s.get("type") in strategy.TRADING_TYPES]:
        if st.get("list") == "GROWTH":
            if g is None:
                gl = universe.load_list()
                gc, _ = universe.get_charts(gl, span="max")
                g = (gc, {s: n for s, n, _, _ in gl})
            ch, nm = g
        else:
            if w is None:
                w = feedback.load_charts()
            ch, nm = w
        tr = feedback.run_bt(st, ch, nm, mood, today)
        first = min((t["entry_date"] for t in tr), default=today)
        res = {}
        for key, words, sb in SIZES:
            kw = dict(capital=float(st.get("capital", 1e6)), pct=float(st.get("pct", 10)), rank=st.get("rank"),
                      pause_dd=strategy.PAUSE_DD, mood=mood, size_by_market=sb)
            a = strategy.portfolio(tr, first, **kw)
            l2 = strategy.portfolio(tr, (datetime.fromisoformat(today) - timedelta(days=730)).strftime("%Y-%m-%d"), **kw)
            l5 = strategy.portfolio(tr, (datetime.fromisoformat(today) - timedelta(days=1826)).strftime("%Y-%m-%d"), **kw)
            ys = {}
            for y in range(int(first[:4]), int(today[:4]) + 1):
                r = strategy.portfolio(tr, f"{y}-01-01", f"{y + 1}-01-01", **kw)
                if r["trades"]:
                    ys[str(y)] = r["return_pct"]
            res[key] = {"words": words, "all": {k: a[k] for k in ("return_pct", "max_drawdown_pct", "trades")},
                        "last5y": {k: l5[k] for k in ("return_pct", "max_drawdown_pct")},
                        "last2y": {k: l2[k] for k in ("return_pct", "max_drawdown_pct")}, "years": ys}
        out["strategies"][st["id"]] = {"name": st["name"], "since": first, "sizes": res}
        print(st["id"], {k: (v["all"]["return_pct"], v["all"]["max_drawdown_pct"]) for k, v in res.items()})
    storage.save_json("size_study.json", out)


if __name__ == "__main__":
    run()
