"""Deep market-based position size study (14 Dec 2026). For every paper strategy, on its full backtest trades:
1. Trade quality by market condition (4 definitions of a weak Smallcap 100 market) with bootstrap confidence intervals.
2. Size rules: for each definition, weak-market size 0 / 25 / 50 / 75 % (+ strong 1.25× variants), replayed with the
   normal capital, % per trade and 15% safety pause - only over the years with Smallcap 100 data.
3. Risk-adjusted numbers (CAGR, biggest fall, CAGR / fall, monthly Sharpe, Ulcer index), year by year, and rolling
   3-year windows (every January and July) to see how often a rule beats 'same size' - not just one lucky path.
Result: data/size_study2.json."""
import bisect
import math
import random
from datetime import datetime, timedelta, timezone

import feedback
import market
import storage
import strategy
import universe

IST = timezone(timedelta(hours=5, minutes=30))


def ema(xs, n):
    a, out, e = 2 / (n + 1), [], None
    for x in xs:
        e = x if e is None else e + a * (x - e)
        out.append(e)
    return out


class Regimes:
    def __init__(self, hist):
        self.t, c = hist["t"], hist["c"]
        e50, e200 = ema(c, 50), ema(c, 200)
        hi, w = [], []
        for i, x in enumerate(c):
            w.append(x)
            if len(w) > 252:
                w.pop(0)
            hi.append(max(w))
        self.weak = {
            "below_ema50": [c[i] < e50[i] for i in range(len(c))],
            "below_ema200": [c[i] < e200[i] for i in range(len(c))],
            "ema50_below_ema200": [e50[i] < e200[i] for i in range(len(c))],
            "fall_10pct": [c[i] < hi[i] * 0.90 for i in range(len(c))],
        }
        self.ok_from = self.t[min(250, len(self.t) - 1)]

    def is_weak(self, key, day):
        k = bisect.bisect_right(self.t, day) - 1
        if k < 250:
            return None
        return self.weak[key][k]


def risk(pf, start, end):
    curve = pf.get("curve") or []
    cap = pf["capital"]
    eq = [cap] + [v for _, v in curve]
    rets = [eq[i] / eq[i - 1] - 1 for i in range(1, len(eq)) if eq[i - 1] > 0]
    years = max(0.5, (datetime.fromisoformat(end) - datetime.fromisoformat(start)).days / 365.25)
    final = pf["final"]
    cagr = ((final / cap) ** (1 / years) - 1) * 100 if final > 0 else -100
    peak, sq = cap, []
    for v in eq:
        peak = max(peak, v)
        sq.append(((peak - v) / peak * 100) ** 2)
    ulcer = math.sqrt(sum(sq) / len(sq)) if sq else 0
    mu = sum(rets) / len(rets) if rets else 0
    sd = math.sqrt(sum((r - mu) ** 2 for r in rets) / max(1, len(rets) - 1)) if len(rets) > 1 else 0
    dd = pf["max_drawdown_pct"]
    return {"cagr": round(cagr, 2), "dd": dd, "mar": round(cagr / dd, 2) if dd else None,
            "sharpe": round(mu / sd * math.sqrt(12), 2) if sd else None, "ulcer": round(ulcer, 2),
            "ret": pf["return_pct"], "trades": pf["trades"]}


def boot_diff(a, b, n=3000, seed=7):
    """95% interval of mean(a) - mean(b) by bootstrap."""
    if len(a) < 5 or len(b) < 5:
        return None
    rnd = random.Random(seed)
    ds = []
    for _ in range(n):
        x = [rnd.choice(a) for _ in a]
        y = [rnd.choice(b) for _ in b]
        ds.append(sum(x) / len(x) - sum(y) / len(y))
    ds.sort()
    return [round(ds[int(0.025 * n)], 2), round(ds[int(0.975 * n)], 2)]


def run():
    today = datetime.now(IST).strftime("%Y-%m-%d")
    cfg = storage.load_json("strategies.json", {})
    hist = market.history()
    mood = market.Mood(hist)
    R = Regimes(hist)
    out = {"as_of": today, "index_from": hist["t"][0], "test_from": R.ok_from, "strategies": {}}
    print("Smallcap 100 data from", hist["t"][0], "- tests from", R.ok_from)
    variants = {"same": ("Same size always (now)", None, 1, 1)}
    for key in R.weak:
        for wm in (0, 0.25, 0.5, 0.75):
            variants[f"{key}:{wm}"] = (f"{key}: weak {wm:.0%} size", key, 1, wm)
    for wm in (0.5, 0.75):
        variants[f"below_ema50:1.25/{wm}"] = (f"below_ema50: strong 125% / weak {wm:.0%}", "below_ema50", 1.25, wm)
    w = g = None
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
        start = max(R.ok_from, min((t["entry_date"] for t in tr), default=today))
        closed = [t for t in tr if t["status"] == "closed" and t["entry_date"] >= start]
        # 1. trade quality by market condition
        q = {}
        for key in R.weak:
            wk = [t["pnl_pct"] for t in closed if R.is_weak(key, t["entry_date"])]
            sg = [t["pnl_pct"] for t in closed if R.is_weak(key, t["entry_date"]) is False]
            f = lambda xs: {"n": len(xs), "avg": round(sum(xs) / len(xs), 2) if xs else None,
                            "win": round(sum(1 for x in xs if x > 0) / len(xs) * 100, 1) if xs else None,
                            "pf": round(sum(x for x in xs if x > 0) / max(1e-9, -sum(x for x in xs if x < 0)), 2) if xs else None}
            q[key] = {"weak": f(wk), "strong": f(sg), "diff_ci95": boot_diff(wk, sg)}
        # 2-3. size rules
        kw = dict(capital=float(st.get("capital", 1e6)), pct=float(st.get("pct", 10)), rank=st.get("rank"),
                  pause_dd=strategy.PAUSE_DD, mood=mood)
        windows = []
        y0 = int(start[:4])
        for y in range(y0, int(today[:4]) - 2):
            for m in ("01", "07"):
                a, b = f"{y}-{m}-01", f"{y + 3}-{m}-01"
                if a >= start and b <= today:
                    windows.append((a, b))
        res = {}
        base_w = None
        for vk, (words, key, sm, wm) in variants.items():
            fn = None if key is None else (lambda d, key=key, sm=sm, wm=wm: (wm if R.is_weak(key, d) else sm) if R.is_weak(key, d) is not None else 1)
            full = strategy.portfolio(tr, start, size_fn=fn, **kw)
            r = {"words": words, "full": risk(full, start, today)}
            r["years"] = {}
            for y in range(y0, int(today[:4]) + 1):
                p = strategy.portfolio(tr, max(start, f"{y}-01-01"), f"{y + 1}-01-01", size_fn=fn, **kw)
                if p["trades"]:
                    r["years"][str(y)] = {"ret": p["return_pct"], "dd": p["max_drawdown_pct"]}
            wr = []
            for a, b in windows:
                p = strategy.portfolio(tr, a, b, size_fn=fn, **kw)
                wr.append(risk(p, a, b))
            r["windows"] = wr
            if vk == "same":
                base_w = wr
            else:
                n = len(wr)
                r["vs_same"] = {"windows": n,
                                "higher_cagr": sum(1 for x, y in zip(wr, base_w) if x["cagr"] >= y["cagr"]),
                                "lower_dd": sum(1 for x, y in zip(wr, base_w) if x["dd"] <= y["dd"]),
                                "better_mar": sum(1 for x, y in zip(wr, base_w) if (x["mar"] or 0) >= (y["mar"] or 0)),
                                "median_cagr_gap": round(sorted(x["cagr"] - y["cagr"] for x, y in zip(wr, base_w))[n // 2], 2) if n else None,
                                "median_dd_gap": round(sorted(x["dd"] - y["dd"] for x, y in zip(wr, base_w))[n // 2], 2) if n else None}
            res[vk] = r
        out["strategies"][st["id"]] = {"name": st["name"], "from": start, "trades": len(closed), "quality": q, "sizes": res,
                                       "windows": windows}
        print(st["id"], start, len(closed), {k: (v["full"]["cagr"], v["full"]["dd"]) for k, v in list(res.items())[:6]})
    storage.save_json("size_study2.json", out)


if __name__ == "__main__":
    run()
