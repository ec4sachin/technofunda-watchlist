"""Time stop study (17 Dec 2026, Sacheen): Positional Trading and Smart Switch.
Time stop = before the +30% target is booked, sell everything at the close when the trade is N trading days old
and the close is still below the buy price + G%. Tested on the Positional rules (Smart Switch uses them while the
Smallcap 100 is above its EMA 50; in weak markets Smart Switch already uses the Swing time stop: 10 days, +3%).
Each variant is replayed with the strategy's own capital, % per trade, rank, 15% safety pause and market-based size.
Usage: python src/timestop_study.py watch   (SP + DT + MR stocks)   |   python src/timestop_study.py growth (865 growth list)
Result: data/timestop_study_<set>.json."""
import sys
from datetime import datetime, timedelta, timezone

import feedback
import market
import storage
import strategy
import universe
from size_study2 import risk

IST = timezone(timedelta(hours=5, minutes=30))

FULL = [None] + [(n, g) for n in (10, 15, 20, 30, 40, 50, 60) for g in (0.0, 0.03, 0.05, 0.10)]
SHORT = [None, (10, 0.03), (15, 0.05), (20, 0.0), (20, 0.05), (30, 0.05), (30, 0.10), (40, 0.10)]


def key_of(v):
    return "none" if v is None else f"{v[0]}d_{int(round(v[1] * 100))}pct"


def trade_stats(tr):
    cl = [t for t in tr if t["status"] == "closed"]
    ts = [t for t in cl if t.get("_ts_new")]
    f = lambda xs: round(sum(xs) / len(xs), 2) if xs else None  # noqa: E731
    return {"closed": len(cl), "win": f([100.0 if t["pnl"] > 0 else 0.0 for t in cl]), "avg_pct": f([t["pnl_pct"] for t in cl]),
            "avg_days": f([t.get("hold_days", 0) for t in cl]),
            "big_winners": sum(1 for t in cl if t["pnl_pct"] >= 50),
            "time_stopped": len(ts), "time_stopped_avg_pct": f([t["pnl_pct"] for t in ts])}


def run(which):
    today = datetime.now(IST).strftime("%Y-%m-%d")
    cfg = storage.load_json("strategies.json", {})
    mood = market.Mood(market.history())
    if which == "growth":
        gl = universe.load_list()
        charts, _ = universe.get_charts(gl, span="max")
        names = {s: n for s, n, _, _ in gl}
        variants = FULL
    else:
        charts, names = feedback.load_charts()
        variants = FULL
    print(which, len(charts), "stocks")
    out = {"as_of": today, "set": which, "stocks": len(charts), "strategies": {}}
    pos_rules = dict(strategy.RULES["positional"])
    for sid in ("positional", "switch"):
        st = next((s for s in cfg.get("strategies") or [] if s.get("id") == sid), None)
        if not st:
            continue
        st = dict(st, list="SP")
        kw = dict(capital=float(st.get("capital", 1e6)), pct=float(st.get("pct", 12)), rank=st.get("rank"),
                  pause_dd=strategy.PAUSE_DD, mood=mood, size_fn=strategy.size_fn_of(st, mood))
        res, base = {}, None
        for v in variants:
            strategy.RULES["positional"] = dict(pos_rules, time_stop=v)
            t0 = datetime.now()
            try:
                tr = feedback.run_bt(st, charts, names, mood, today)
            finally:
                strategy.RULES["positional"] = pos_rules
            for t in tr:   # mark trades that the NEW (positional) time stop closed
                t["_ts_new"] = any("Time stop" in str(x.get("reason", "")) and v and f"({v[0]} days" in x["reason"] for x in t["exits"])
            start = min((t["entry_date"] for t in tr), default=today)
            two = (datetime.fromisoformat(today) - timedelta(days=730)).strftime("%Y-%m-%d")
            full = strategy.portfolio(tr, start, **kw)
            last2 = strategy.portfolio(tr, two, **kw)
            years = {}
            for y in range(int(start[:4]), int(today[:4]) + 1):
                p = strategy.portfolio(tr, max(start, f"{y}-01-01"), f"{y + 1}-01-01", **kw)
                if p["trades"]:
                    years[str(y)] = {"ret": p["return_pct"], "dd": p["max_drawdown_pct"], "trades": p["trades"]}
            windows = []
            for y in range(int(start[:4]) + 1, int(today[:4]) - 2):
                for m in ("01", "07"):
                    a, b = f"{y}-{m}-01", f"{y + 3}-{m}-01"
                    if b <= today:
                        windows.append(risk(strategy.portfolio(tr, a, b, **kw), a, b))
            r = {"rule": None if v is None else {"days": v[0], "gain_pct": v[1] * 100},
                 "full": risk(full, start, today), "skipped": full["skipped"], "win_rate": full.get("win_rate"),
                 "last2y": {"ret": last2["return_pct"], "dd": last2["max_drawdown_pct"], "trades": last2["trades"]},
                 "years": years, "windows": windows, "trades": trade_stats(tr)}
            if v is None:
                base = r
            else:
                bw = base["windows"]
                n = len(windows)
                r["vs_none"] = {"windows": n,
                                "higher_cagr": sum(1 for x, y in zip(windows, bw) if x["cagr"] >= y["cagr"]),
                                "lower_dd": sum(1 for x, y in zip(windows, bw) if x["dd"] <= y["dd"]),
                                "better_mar": sum(1 for x, y in zip(windows, bw) if (x["mar"] or 0) >= (y["mar"] or 0)),
                                "years_better": sum(1 for y, x in years.items() if y in base["years"] and x["ret"] >= base["years"][y]["ret"]),
                                "years": len(years)}
            res[key_of(v)] = r
            print(sid, key_of(v), r["full"]["cagr"], r["full"]["dd"], r["last2y"]["ret"], r["trades"]["time_stopped"],
                  f"{(datetime.now() - t0).seconds}s", flush=True)
        out["strategies"][sid] = {"name": st["name"], "from": start, "variants": res}
        storage.save_json(f"timestop_study_{which}.json", out)   # save as we go
    storage.save_json(f"timestop_study_{which}.json", out)


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "watch")
