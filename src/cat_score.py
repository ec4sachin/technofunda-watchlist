"""Catalyst score + forecast scorecard (18 Dec 2026, Sacheen).

1. Forecast log (data/forecast_log.json): every next-quarter forecast (Claude's "nextq" and Screener's expected numbers)
   is saved before the results come out; when the quarter appears in the Screener data the robot fills the actual
   numbers. Gives a hit rate per stock and for the whole list, and the beat / in line / miss history.
2. "Priced in?" numbers from the robot: 6-month return, return since the biggest catalyst was announced, PEG.
3. Catalyst score out of 10, a FIXED checklist on the facts the Catalyst task collects in catalysts.json[CODE]["cx"]:
   size 0-3 + timing 0-2 + guidance & surprises 0-2 + smart money & re-rating 0-1 + negatives 0-1 + priced in 0-1."""
import json
import os
from datetime import datetime, timedelta

import storage
from mgmt_score import _clamp, _g, _num

PARTS = (("size", "Catalyst size", 3), ("timing", "Timing", 2), ("guidance", "Guidance & surprises", 2),
         ("money", "Smart money & re-rating", 1), ("negatives", "Negatives", 1), ("priced", "Priced in?", 1))
STALE_DAYS = 30
LOG = "forecast_log.json"
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# hit = forecast close enough to the actual result
HIT_SALES_PTS, HIT_PROFIT_PTS, HIT_EPS_PCT = 10, 20, 15
# surprise = actual profit growth vs expected profit growth (points)
BEAT_PTS = 10


def _qnext(label, months=3):
    try:
        m, y = label.split()
        i = MON.index(m[:3]) + months
        return f"{MON[i % 12]} {int(y) + i // 12}"
    except (ValueError, IndexError):
        return None


def _yoy(q, key, label, step):
    """Actual yoy growth % of quarter `label` from the Screener quarters block."""
    t = (q or {}).get("t") or []
    vals = (q or {}).get(key) or []
    if label not in t:
        return None, None
    i = t.index(label)
    cur = vals[i] if i < len(vals) else None
    back = i - (12 // step)
    old = vals[back] if 0 <= back < len(vals) else None
    if cur is None:
        return None, None
    if old is None or old <= 0:
        return None, cur
    return round((cur - old) / old * 100, 1), cur


def update_log(snaps, cats, today, log=None):
    """Save forecasts before results; fill actuals after. Returns the log dict."""
    log = storage.load_json(LOG, {}) if log is None else log
    for sym, snap in snaps.items():
        q = (snap or {}).get("quarters") or {}
        t = q.get("t") or []
        if not t:
            continue
        step = int(snap.get("result_period_months") or 3)
        nxt = _qnext(t[-1], step)
        # Claude's forecast (only while its quarter is still to come)
        nq = (cats.get(sym) or {}).get("nextq") or {}
        if nq.get("q") and nq["q"] not in t:
            e = log.setdefault(f"{sym}|{nq['q']}", {"sym": sym, "q": nq["q"]})
            if "actual" not in e:
                e["claude"] = {k: _num(nq.get(k)) for k in ("sales_g", "profit_g", "eps", "eps_g", "opm")}
                e["claude_date"] = nq.get("date") or today
        # Screener's expected numbers are for the quarter after the last one shown
        if nxt and any(snap.get(k) is not None for k in ("exq_sales", "exq_profit", "exq_eps", "exq_sales_g", "exq_profit_g")):
            e = log.setdefault(f"{sym}|{nxt}", {"sym": sym, "q": nxt})
            if "actual" not in e:
                e["screener"] = {k[4:]: _num(snap.get(k)) for k in ("exq_sales", "exq_profit", "exq_eps", "exq_sales_g", "exq_profit_g")}
                e["screener_date"] = today
        # actuals
        for key, e in log.items():
            if e.get("sym") != sym or "actual" in e or e.get("q") not in t:
                continue
            sg, s = _yoy(q, "sales", e["q"], step)
            pg, p = _yoy(q, "profit", e["q"], step)
            eg, eps = _yoy(q, "eps", e["q"], step)
            e["actual"] = {"sales_g": sg, "profit_g": pg, "eps": eps, "eps_g": eg, "sales": s, "profit": p}
            e["checked"] = today
            _grade(e)
    storage.save_json(LOG, log)
    return log


def _grade(e):
    a = e.get("actual") or {}
    for who in ("claude", "screener"):
        f = e.get(who) or {}
        if not f:
            continue
        fs, fp, fe = f.get("sales_g"), f.get("profit_g"), f.get("eps")
        g = {}
        if fs is not None and a.get("sales_g") is not None:
            g["sales_err"] = round(fs - a["sales_g"], 1)
        if fp is not None and a.get("profit_g") is not None:
            g["profit_err"] = round(fp - a["profit_g"], 1)
        if fe is not None and a.get("eps"):
            g["eps_err_pct"] = round((fe - a["eps"]) / abs(a["eps"]) * 100, 1)
        if g:
            g["hit"] = all([abs(g.get("sales_err", 0)) <= HIT_SALES_PTS, abs(g.get("profit_err", 0)) <= HIT_PROFIT_PTS,
                            abs(g.get("eps_err_pct", 0)) <= HIT_EPS_PCT])
            e[who + "_grade"] = g
    exp = (e.get("claude") or {}).get("profit_g")
    if exp is None:
        exp = (e.get("screener") or {}).get("profit_g")
    if exp is not None and a.get("profit_g") is not None:
        d = a["profit_g"] - exp
        e["surprise"] = "beat" if d > BEAT_PTS else "miss" if d < -BEAT_PTS else "in line"


def scorecard(log):
    """Per stock and overall: forecasts checked, hits, surprise history (newest first)."""
    per, tot = {}, {"claude": [0, 0], "screener": [0, 0]}
    for e in sorted(log.values(), key=lambda x: x.get("checked") or ""):
        if "actual" not in e:
            continue
        p = per.setdefault(e["sym"], {"claude": [0, 0], "screener": [0, 0], "surprises": []})
        for who in ("claude", "screener"):
            g = e.get(who + "_grade")
            if g:
                p[who][1] += 1
                tot[who][1] += 1
                if g.get("hit"):
                    p[who][0] += 1
                    tot[who][0] += 1
        if e.get("surprise"):
            p["surprises"].insert(0, {"q": e["q"], "s": e["surprise"], "exp": (e.get("claude") or e.get("screener") or {}).get("profit_g"),
                                      "act": (e.get("actual") or {}).get("profit_g")})
    for p in per.values():
        p["surprises"] = p["surprises"][:4]
    return per, tot


def _closes(sym):
    p = os.path.join(storage.ROOT if hasattr(storage, "ROOT") else os.path.dirname(storage.DATA), "docs", "charts", f"{sym}.json")
    try:
        with open(p) as fh:
            d = json.load(fh)
        return d.get("t") or [], d.get("c") or []
    except (OSError, ValueError):
        return [], []


def priced(sym, f, x, today):
    """Robot numbers: 6-month return, return since the biggest catalyst was announced, PEG."""
    t, c = _closes(sym)
    out = {}
    if t and c:
        last = c[-1]
        cut = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=182)).strftime("%Y-%m-%d")
        i = next((k for k, d in enumerate(t) if d >= cut), None)
        if i is not None and c[i]:
            out["ret_6m"] = round((last / c[i] - 1) * 100, 1)
        items = [it for it in (x.get("items") or []) if it.get("sign", "+") != "-" and it.get("since")]
        if items:
            big = max(items, key=lambda it: _num(it.get("impact_cr")) or 0)
            j = next((k for k, d in enumerate(t) if d >= big["since"]), None)
            if j is not None and c[j]:
                out["ret_since"] = round((last / c[j] - 1) * 100, 1)
                out["since"] = big["since"]
                out["since_what"] = str(big.get("what", ""))[:60]
    pe, pg = _g(f, "pe"), _g(f, "profit_growth_3y")
    if pe is not None and pe > 0 and pg is not None and pg > 0:
        out["peg"] = round(pe / pg, 2)
    return out


def annual_sales(f):
    q = (f or {}).get("quarters") or {}
    s = [v for v in (q.get("sales") or []) if v is not None]
    n = 2 if int((f or {}).get("result_period_months") or 3) == 6 else 4
    return sum(s[-n:]) if len(s) >= n else None


def _month(s):
    try:
        return datetime.strptime(str(s)[:7], "%Y-%m")
    except ValueError:
        return None


def score(sym, f, cat, sc, today):
    f, cat = f or {}, cat or {}
    x = cat.get("cx") or {}
    pi = priced(sym, f, x, today)
    res = {"parts": {}, "why": {}, "priced": pi, "sales_annual": annual_sales(f)}
    now = datetime.strptime(today, "%Y-%m-%d")
    if x:
        why, pts = [], 0.0
        sales = res["sales_annual"]
        pos = [it for it in (x.get("items") or []) if it.get("sign", "+") != "-" and it.get("status", "upcoming") != "done"]
        imp = sum(_num(it.get("impact_cr")) or 0 for it in pos)
        if sales and imp:
            pct = imp / sales * 100
            pts = 3 if pct >= 30 else 2 if pct >= 15 else 1 if pct >= 5 else 0
            why.append(f"{pts:g}: catalysts worth ₹{imp:,.0f} cr = {pct:.0f}% of yearly sales (₹{sales:,.0f} cr)")
        else:
            why.append("0: no ₹-sized positive catalyst")
        if (x.get("stage") or "") == "early" and pts < 3:
            pts += 0.5
            why.append("+0.5 structural change at an early stage")
        res["parts"]["size"], res["why"]["size"] = _clamp(pts, 3), why

        why, pts = [], 0.0
        soon = later = 0
        for it in pos:
            m = _month(it.get("expected") or "")
            if m is None:
                continue
            d = (m - now).days
            if -31 <= d <= 183:
                soon += 1
            elif d <= 366:
                later += 1
        if soon:
            pts += 1.5 if soon >= 2 else 1
            why.append(f"+{1.5 if soon >= 2 else 1:g} {soon} catalyst(s) due within 6 months")
        elif later:
            pts += 0.5
            why.append(f"+0.5 {later} catalyst(s) due in 6-12 months")
        if (x.get("stage") or "") in ("early", "middle"):
            pts += 0.5
            why.append(f"+0.5 structural change {x['stage']} stage")
        if not why:
            why.append("0: no dated catalyst in the next 12 months")
        res["parts"]["timing"], res["why"]["timing"] = _clamp(pts, 2), why

        why, pts = [], 1.0
        gh = [g for g in (x.get("guide_hist") or []) if g.get("dir")]
        if gh:
            last = sorted(gh, key=lambda g: str(g.get("date", "")))[-1]
            if last["dir"] == "raised":
                pts += 1
                why.append(f"+1 guidance raised ({last.get('date', '')}: {last.get('what', '')})")
            elif last["dir"] == "cut":
                pts -= 1
                why.append(f"-1 guidance cut ({last.get('date', '')}: {last.get('what', '')})")
            else:
                why.append(f"0 guidance kept ({last.get('date', '')})")
        sur = [s["s"] for s in (sc or {}).get("surprises", [])[:2]]
        if sur and all(s == "beat" for s in sur):
            pts += 0.5
            why.append("+0.5 results beat expectations " + ("twice" if len(sur) == 2 else "last quarter"))
        elif sur and sur[0] == "miss":
            pts -= 0.5
            why.append("-0.5 last results missed expectations")
        if not why:
            why.append("1: no guidance change or results check yet")
        res["parts"]["guidance"], res["why"]["guidance"] = _clamp(pts, 2), why

        why, pts = [], 0.0
        sm = x.get("smart_money") or {}
        if (_num(sm.get("mf_change_qtr")) or 0) >= 0.5 or (_num(sm.get("fii_change_qtr")) or 0) >= 0.5 or sm.get("marquee_buy"):
            pts += 0.5
            why.append("+0.5 smart money buying (" + ", ".join(filter(None, [
                f"MF +{sm['mf_change_qtr']}" if (_num(sm.get("mf_change_qtr")) or 0) >= 0.5 else "",
                f"FII +{sm['fii_change_qtr']}" if (_num(sm.get("fii_change_qtr")) or 0) >= 0.5 else "",
                "; ".join(sm.get("marquee_buy") or [])[:60]])) + ")")
        rr = [r for r in (x.get("rerating") or []) if r]
        if rr:
            pts += 0.5
            why.append("+0.5 re-rating trigger: " + "; ".join(rr[:2]))
        if not why:
            why.append("0: no smart-money buying or re-rating trigger")
        res["parts"]["money"], res["why"]["money"] = _clamp(pts, 1), why

        why, pts = [], 1.0
        ng = x.get("negatives") or {}
        lk = _month(ng.get("lockin_expiry") or "")
        if lk and 0 <= (lk - now).days <= 92:
            pts -= 0.5
            why.append(f"-0.5 share lock-in ends {ng['lockin_expiry']}")
        for k, txt in (("dilution_planned", "fresh share issue / dilution planned"), ("order_book_falling", "order book falling"),
                       ("rm_spike", "raw material price spike"), ("customer_loss", "lost a big customer"),
                       ("plant_issue", "plant shutdown / fire / strike"), ("policy_risk", "policy / duty change risk")):
            if ng.get(k):
                pts -= 0.5
                why.append(f"-0.5 {txt}")
        for o in [o for o in (ng.get("other") or []) if o][:2]:
            pts -= 0.5
            why.append(f"-0.5 {o}")
        if not why:
            why.append("1: no negative catalyst found")
        res["parts"]["negatives"], res["why"]["negatives"] = _clamp(pts, 1), why
    why, pts = [], 1.0
    if pi.get("ret_6m") is not None and pi["ret_6m"] >= 60:
        pts -= 0.5
        why.append(f"-0.5 already up {pi['ret_6m']:g}% in 6 months")
    if pi.get("ret_since") is not None and pi["ret_since"] >= 50:
        pts -= 0.5
        why.append(f"-0.5 up {pi['ret_since']:g}% since '{pi.get('since_what', '')}' ({pi['since']})")
    if pi.get("peg") is not None and pi["peg"] > 2:
        pts -= 0.5
        why.append(f"-0.5 expensive for its growth (PEG {pi['peg']:g})")
    if not why:
        why.append("1: not priced in yet" + (f" (6m {pi['ret_6m']:+g}%" + (f", PEG {pi['peg']:g})" if pi.get("peg") is not None else ")") if pi.get("ret_6m") is not None else ""))
    res["parts"]["priced"], res["why"]["priced"] = _clamp(pts, 1), why
    res["total"] = _clamp(sum(res["parts"].values()), 10) if x else None
    return res


def stale(cat, snap, today):
    x = (cat or {}).get("cx")
    if not x:
        return "no catalyst checklist"
    q = ((snap or {}).get("quarters") or {}).get("t") or []
    if q and x.get("results_upto") and q[-1] != x["results_upto"]:
        return f"new results ({q[-1]})"
    try:
        days = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(x.get("date", "2000-01-01"), "%Y-%m-%d")).days
    except ValueError:
        days = 999
    return f"older than {STALE_DAYS} days" if days > STALE_DAYS else None


def build(lists, snaps, cats, today):
    """Forecast log + scorecard, scores of every listed stock, and the refresh queue for the Catalyst task."""
    log = update_log(snaps, cats, today)
    per, tot = scorecard(log)
    out, queue = {}, []
    order = {"no catalyst": 0, "new results": 1, "older than": 2}
    for list_name, items in lists:
        for sym, row in items.items():
            sc = score(sym, snaps.get(sym), cats.get(sym), per.get(sym), today)
            sc["forecast"] = per.get(sym)
            why = stale(cats.get(sym), snaps.get(sym), today)
            sc["stale"] = why
            out[sym] = sc
            if why:
                queue.append({"symbol": sym, "name": row.get("name", ""), "list": list_name, "why": why,
                              "p": next((v for k, v in order.items() if why.startswith(k)), 9)})
    queue.sort(key=lambda q: (q["p"], q["list"] != "SP", q["symbol"]))
    for q in queue:
        q.pop("p")
    acc = {w: {"hits": v[0], "checked": v[1], "pct": round(v[0] / v[1] * 100) if v[1] else None} for w, v in tot.items()}
    return out, queue, acc
