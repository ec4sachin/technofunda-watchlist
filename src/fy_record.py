"""Financial-year record of every paper-trading strategy (8 Dec 2026, Sacheen: "keep performance records of each
strategy for every financial year, so in future I can see the past performance of each strategy").

Indian financial year: 1 April – 31 March ("2026-27" = 1 Apr 2026 – 31 Mar 2027).
For every strategy that has traded (ON or OFF) and every year it was active:
  start / end equity, return %, realised profit ₹ (exits booked in the year), closed trades (closed in the year),
  wins, win rate, average win / loss %, profit factor, best / worst trade %, biggest fall of the equity in the year,
  trades still open at year end, and the Smallcap 100 over the same days.
The current year is updated every run ("running"); once a year is over it is saved one last time and then frozen
("final") – it is never changed again, even if old trades are later removed from the trade book.
Saved in data/fy_performance.json.
"""
from datetime import date

import storage

FILE = "fy_performance.json"


def fy_of(d):
    """'2026-11-05' -> '2026-27'."""
    y, m = int(d[:4]), int(d[5:7])
    s = y if m >= 4 else y - 1
    return f"{s}-{str(s + 1)[-2:]}"


def fy_range(fy):
    s = int(fy[:4])
    return f"{s}-04-01", f"{s + 1}-03-31"


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _idx(idx, a, b):
    try:
        t, c = idx["t"], idx["c"]
        i0 = next(i for i, d in enumerate(t) if d >= a)
        i1 = max(i for i, d in enumerate(t) if d <= b)
        return round((c[i1] / c[i0] - 1) * 100, 1) if i1 >= i0 else None
    except Exception:
        return None


def year_record(sid, fy, book, eq_hist, start_equity, idx, today):
    a, b = fy_range(fy)
    end = min(b, today)
    trades = [t for t in (book.get("closed") or []) + (book.get("open") or []) if t.get("strategy") == sid]
    closed = [t for t in trades if t.get("status") == "closed" and a <= str(t.get("closed_on") or "")[:10] <= b]
    rets = [_f(t.get("pnl_pct")) for t in closed if _f(t.get("pnl_pct")) is not None]
    wins, losses = [r for r in rets if r > 0], [r for r in rets if r <= 0]
    gp = sum(t.get("pnl") or 0 for t in closed if (t.get("pnl") or 0) > 0)
    gl = -sum(t.get("pnl") or 0 for t in closed if (t.get("pnl") or 0) <= 0)
    booked = sum(x.get("pnl") or 0 for t in trades for x in t.get("exits") or [] if a <= str(x.get("date") or "")[:10] <= b)
    first = min([str(t.get("entry_date") or "")[:10] for t in trades if a <= str(t.get("entry_date") or "")[:10] <= b] or [a])
    h = [(d, v) for d, v in eq_hist if a <= d <= b]
    end_eq = h[-1][1] if h else start_equity   # last saved equity of the year (today's for the running year)
    peak, dd = start_equity, 0.0
    for _, v in h:
        peak = max(peak, v)
        dd = max(dd, (peak - v) / peak * 100)
    opn = sum(1 for t in trades if str(t.get("entry_date") or "")[:10] <= end
              and (t.get("status") != "closed" or str(t.get("closed_on") or "")[:10] > end))
    since = max(a, first)
    ret = round((end_eq / start_equity - 1) * 100, 2) if start_equity else None
    ix = _idx(idx, since, end)
    return {"fy": fy, "from": since, "to": end, "final": b < today, "start_equity": round(start_equity), "end_equity": round(end_eq),
            "return_pct": ret, "booked_pnl": round(booked), "closed": len(rets), "wins": len(wins),
            "win_rate": round(len(wins) / len(rets) * 100, 1) if rets else None,
            "avg_win_pct": round(sum(wins) / len(wins), 2) if wins else None,
            "avg_loss_pct": round(sum(losses) / len(losses), 2) if losses else None,
            "profit_factor": round(gp / gl, 2) if gl > 0 else (None if not gp else 99.0),
            "best_pct": max(rets) if rets else None, "worst_pct": min(rets) if rets else None,
            "max_drawdown_pct": round(dd, 1), "open_at_end": opn, "index_pct": ix,
            "beat_index": None if ret is None or ix is None else ret > ix}


def mtm(sid, book):
    """Capital today with open trades valued at their last price: booked capital + (last price − buy price) × qty left."""
    eq = _f(((book.get("capital") or {}).get(sid) or {}).get("equity"))
    if eq is None:
        return None
    for t in book.get("open") or []:
        if t.get("strategy") == sid and _f(t.get("ltp")) is not None and _f(t.get("entry")) is not None:
            eq += (_f(t["ltp"]) - _f(t["entry"])) * (_f(t.get("remaining")) or 0)
    return round(eq, 2)


def build(strat_cfg, book, idx, today, eq_all=None, data=None):
    """Daily capital of every strategy, open trades at market price, is kept here in "equity" {sid: [[date, value]]}.
    eq_all (tests) replaces it."""
    data = storage.load_json(FILE, {}) if data is None else data
    if eq_all is None:
        eq_all = data.setdefault("equity", {})
        for sid in book.get("capital") or {}:
            v = mtm(sid, book)
            h = eq_all.setdefault(sid, [])
            if v is not None:
                if h and h[-1][0] == today:
                    h[-1][1] = v
                else:
                    h.append([today, v])
    out = data.setdefault("strategies", {})
    names = {s.get("id"): s for s in strat_cfg.get("strategies") or []}
    cap = book.get("capital") or {}
    sids = set(cap) | {t.get("strategy") for t in (book.get("closed") or []) + (book.get("open") or [])}
    for sid in sorted(x for x in sids if x):
        rec = out.setdefault(sid, {"years": {}})
        st = names.get(sid) or {}
        rec["name"] = st.get("name") or rec.get("name") or sid
        rec["list"] = st.get("list") or rec.get("list") or ""
        rec["on"] = bool(st.get("on"))
        trades = [t for t in (book.get("closed") or []) + (book.get("open") or []) if t.get("strategy") == sid]
        dates = [str(t.get("entry_date") or "")[:10] for t in trades if t.get("entry_date")] + [d for d, _ in eq_all.get(sid) or []]
        if not dates:
            continue
        fy, last_fy = fy_of(min(dates)), fy_of(today)
        start_eq = _f((cap.get(sid) or {}).get("start")) or _f(st.get("capital")) or 1_000_000.0
        hist = [list(x) for x in eq_all.get(sid) or []]
        while True:
            old = rec["years"].get(fy)
            if old and old.get("final"):
                start_eq = old.get("end_equity") or start_eq   # frozen year: next year starts from its end
            else:
                r = year_record(sid, fy, book, hist, start_eq, idx, today)
                rec["years"][fy] = r
                start_eq = r["end_equity"]
            if fy == last_fy:
                break
            fy = fy_of(fy_range(fy)[1][:4] + "-04-01")
    data["as_of"] = today
    storage.save_json(FILE, data)
    return data
