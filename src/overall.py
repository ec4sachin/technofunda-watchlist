"""Overall Rank Score out of 100 for every SP / DT stock (2 Dec 2026) – ranks the lists top to bottom and decides which
buy signal is taken first when several come on the same day.

  Fundamental marks (out of 13)              25 points   (weights changed by Sacheen 2 Dec 2026; were 35/20/15/15/15)
  3-month RS (1-99 rating vs all BSE stocks)  20 points
  Next quarter expected profit growth         20 points   0% or less = 0, 40% or more = 20
  Sunrise sector score (out of 10)            20 points
  Chart setup                                 15 points   in the "buy tomorrow" list = 15; else above the 200 EMA by
                                                          0-25% = 10, 25-40% = 6, more = 3; below the 200 EMA = 0
A part that is not known yet gets a middle value (half of RS, a third of next quarter / sector) so a new stock is not pushed down.
"""
import json
import re

W = {"marks": 25, "rs": 20, "nextq": 20, "sector": 20, "setup": 15}


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def marks_of(row, full=13):
    m = re.match(r"\s*([\d.]+)\s*/\s*([\d.]+)", str(row.get("fund_result") or ""))
    if not m or not float(m.group(2)):
        return None
    return float(m.group(1)) / float(m.group(2)) * full


def _mid(a):
    a = [x for x in (a or []) if x is not None]
    return None if not a else (a[0] + a[1]) / 2 if len(a) > 1 else a[0]


def _median(a):
    a = sorted(x for x in a if x is not None)
    if not a:
        return None
    k = len(a) // 2
    return a[k] if len(a) % 2 else (a[k - 1] + a[k]) / 2


def next_q_profit_growth(snap, note):
    """Expected profit growth % of the next quarter vs the same quarter last year – same order as the dashboard's
    "Next Quarter Expected Numbers": Claude forecast > management guidance > Screener's expected numbers > estimate."""
    note, snap = note or {}, snap or {}
    nq = note.get("nextq") or {}
    if _f(nq.get("profit_g")) is not None:
        return _f(nq.get("profit_g"))
    q = snap.get("quarters") or {}
    t = q.get("t") or []
    n = len(t)
    if n < 2:
        return None
    back = 2 if str(snap.get("result_period_months")) == "6" else 4
    j = n - back
    col = lambda k, i: _f((q.get(k) or [None] * n)[i]) if 0 <= i < len(q.get(k) or []) else None
    S0, P0, E0, O0 = (col(k, j) for k in ("sales", "profit", "eps", "opm")) if j >= 0 else (None,) * 4
    if j < 0 or S0 is None:
        return None
    g = note.get("guide") or {}
    sg = _mid((g.get("rev") or {}).get("pct"))
    opm = _mid((g.get("margin") or {}).get("pct")) if (g.get("margin") or {}).get("kind", "EBITDA") != "PAT" else None
    pg = _mid((g.get("profit") or {}).get("pct")) if (g.get("profit") or {}).get("kind", "PAT") != "EBITDA" else None
    if pg is not None:
        return pg
    if sg is not None or opm is not None:
        if sg is None:
            sg = _median([(col("sales", i) - col("sales", i - back)) / col("sales", i - back) * 100
                          for i in range(max(back, n - back), n) if col("sales", i) is not None and (col("sales", i - back) or 0) > 0])
        if opm is None:
            opm = sum(x for x in (col("opm", i) for i in range(n - back, n)) if x is not None) / back
        if sg is not None and P0 and P0 > 0 and O0 and O0 >= 5 and opm:
            return ((1 + sg / 100) * (opm / O0) - 1) * 100
        return sg
    ep, ee = _f(snap.get("exq_profit")), _f(snap.get("exq_eps"))           # Screener's expected quarterly numbers
    if ep is not None and P0 and P0 > 0:
        return (ep - P0) / P0 * 100
    if ee is not None and E0 and E0 > 0:
        return (ee - E0) / E0 * 100
    sg = _median([(col("sales", i) - col("sales", i - back)) / col("sales", i - back) * 100
                  for i in range(max(back, n - back), n) if col("sales", i) is not None and (col("sales", i - back) or 0) > 0])
    npm = [col("profit", i) / col("sales", i) for i in range(n - back, n) if (col("sales", i) or 0) > 0 and col("profit", i) is not None]
    if sg is None or not npm or not P0 or P0 <= 0:
        return None
    return (S0 * (1 + sg / 100) * (sum(npm) / len(npm)) - P0) / P0 * 100


def setup_points(row, ready=False):
    if ready:
        return W["setup"]
    c, e = _f(row.get("last_close")), _f(row.get("ema200"))
    if not c or not e or c < e:
        return 0.0
    gap = (c / e - 1) * 100
    return 10.0 if gap <= 25 else 6.0 if gap <= 40 else 3.0


def score(row, rs3=None, pg=None, sun=None, ready=False, full=13):
    mk = marks_of(row, full)
    parts = {
        "marks": round(W["marks"] * min(mk, full) / full, 1) if mk is not None else 0.0,
        "rs": round(W["rs"] * max(0, min(99, rs3)) / 99, 1) if rs3 is not None else W["rs"] / 2,
        "nextq": round(W["nextq"] * max(0.0, min(40.0, pg)) / 40, 1) if pg is not None else round(W["nextq"] / 3, 1),
        "sector": round(W["sector"] * max(0.0, min(10.0, sun)) / 10, 1) if sun is not None else round(W["sector"] / 3, 1),
        "setup": round(setup_points(row, ready), 1),
    }
    return round(sum(parts.values()), 1), parts


def build(sp, dt, snaps, cat, rs3=None, sunrise=None, ready=(), full=13):
    """{CODE: {score, rank, of, list, lrank, lof, parts, rs3, pg, sun}}
    rank / of: ONE rank over all SP + DT stocks together (Sacheen 30 Dec 2026; was per list); lrank / lof: place in its own list."""
    out = {}
    for name, items in (("SP", sp), ("DT", dt)):
        rows = []
        for sym, row in items.items():
            pg = next_q_profit_growth((snaps or {}).get(sym), (cat or {}).get(sym))
            r3 = (rs3 or {}).get(sym)
            sn = (sunrise or {}).get(sym)
            sc, parts = score(row, r3, pg, sn, sym in set(ready), full)
            out[sym] = {"score": sc, "parts": parts, "rs3": r3, "pg": None if pg is None else round(pg, 1), "sun": sn}
            rows.append(sym)
        rows.sort(key=lambda s: (-out[s]["score"], s))
        for i, s in enumerate(rows):
            out[s]["list"], out[s]["lrank"], out[s]["lof"] = name, i + 1, len(rows)
    allr = sorted(out, key=lambda s: (-out[s]["score"], s))
    for i, s in enumerate(allr):
        out[s]["rank"], out[s]["of"] = i + 1, len(allr)
    return out


def rs3_all(sp, dt, charts):
    """3-month RS rating (1-99) of every stock with a price chart; {} when BSE prices cannot be read."""
    try:
        import rs
        mk = rs.market()
        if not mk:
            return {}
        out = {}
        for items in (sp, dt):
            for sym in items:
                ch = (charts or {}).get(sym)
                if ch and ch.get("t"):
                    r3, _ = rs.rating(ch, mk, upto=3)
                    if r3 is not None:
                        out[sym] = r3
        return out
    except Exception:
        return {}
