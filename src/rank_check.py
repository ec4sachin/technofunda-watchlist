"""Does the Overall rank really work? (2 Dec 2026)

On the first robot run of every month the SP list is split by Overall rank: the top 20, the bottom 20 and all SP
stocks are "bought" at that day's close (equal money each, no costs). Every run updates their prices; a stock that leaves
the lists keeps the last price seen (as if sold then). When the next month starts, the month is closed and a new one opens.

Result per month: average return of the top 20 vs the bottom 20 vs all SP vs the Nifty Smallcap 100 index.
If the top 20 keeps beating the others month after month, the rank works.  Saved in data/rank_check.json.
"""
import storage

FILE = "rank_check.json"
N = 20


def _f(x):
    try:
        v = float(x)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def _idx_close(idx):
    try:
        return float(idx["c"][-1]), idx["t"][-1]
    except Exception:
        return None, None


def _ret(members):
    r = [(m["last"] / m["p0"] - 1) * 100 for m in members if m.get("p0") and m.get("last")]
    return round(sum(r) / len(r), 2) if r else None


def result(p):
    i0, i1 = p.get("idx0"), p.get("idx_last")
    return {"top": _ret(p["groups"]["top"]), "bottom": _ret(p["groups"]["bottom"]), "all": _ret(p["groups"]["all"]),
            "index": round((i1 / i0 - 1) * 100, 2) if i0 and i1 else None}


def update(sp, dt, rank, idx, today, data=None):
    """Update prices, close a finished month and open a new one. Returns (data, closed_month or None)."""
    data = storage.load_json(FILE, {"periods": []}) if data is None else data
    price = {s: _f(r.get("last_close")) for items in (sp, dt) for s, r in items.items()}
    ic, it = _idx_close(idx)
    periods = data.setdefault("periods", [])
    cur = periods[-1] if periods and not periods[-1].get("end") else None
    closed = None
    if cur:                                              # today's prices for the open month
        for g in cur["groups"].values():
            for m in g:
                if price.get(m["s"]):
                    m["last"], m["lastd"] = price[m["s"]], today
                else:
                    m["gone"] = m.get("gone") or today
        if ic:
            cur["idx_last"], cur["idx_lastd"] = ic, it
        cur["result"] = result(cur)
        if today[:7] > cur["start"][:7]:                 # a new month started: close this one
            cur["end"] = today
            closed = cur
            cur = None
    stocks = (rank or {}).get("stocks") or {}
    if cur is None and stocks:
        order = sorted((s for s in sp if s in stocks and price.get(s)), key=lambda s: stocks[s]["rank"])
        if len(order) >= 2 * N:
            mk = lambda syms: [{"s": s, "name": sp[s].get("name", s), "rank": stocks[s]["rank"], "p0": price[s],
                                "last": price[s], "lastd": today} for s in syms]
            periods.append({"start": today, "idx0": ic, "idx_last": ic, "idx_lastd": it,
                            "groups": {"top": mk(order[:N]), "bottom": mk(order[-N:]), "all": mk(order)}})
            periods[-1]["result"] = result(periods[-1])
    done = [p for p in periods if p.get("end") and p.get("result")]
    beat = sum(1 for p in done if p["result"]["top"] is not None and p["result"]["bottom"] is not None
               and p["result"]["top"] > p["result"]["bottom"])
    tot = {}
    for k in ("top", "bottom", "all", "index"):
        v = 1.0
        for p in done:
            if p["result"].get(k) is not None:
                v *= 1 + p["result"][k] / 100
        tot[k] = round((v - 1) * 100, 2)
    data["summary"] = {"months": len(done), "top_beat_bottom": beat, "total": tot}
    storage.save_json(FILE, data)
    return data, closed


def message(p, summary):
    r = p["result"]
    f = lambda v: "—" if v is None else f"{v:+.1f}%"
    win = r["top"] is not None and r["bottom"] is not None and r["top"] > r["bottom"]
    lines = [f"🏆 <b>Rank check – month {p['start'][:7]}</b> ({p['start']} → {p['end']})",
             f"Top 20 ranked: <b>{f(r['top'])}</b>", f"Bottom 20 ranked: {f(r['bottom'])}",
             f"All SP stocks: {f(r['all'])}", f"Smallcap 100 index: {f(r['index'])}",
             ("✅ The top 20 beat the bottom 20 this month." if win else "⚠ The top 20 did NOT beat the bottom 20 this month."),
             f"So far: top 20 beat bottom 20 in {summary['top_beat_bottom']} of {summary['months']} months."]
    return "\n".join(lines)
