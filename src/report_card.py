"""Paper-trading report card (3 Dec 2026): for every strategy that is ON – live paper result next to what its backtest
promised, and a simple verdict.

  Live:      return since switched on (equity vs start), closed trades, win rate, average win / loss %, profit factor,
             biggest fall of the equity (from the daily equity saved here), open trades, Smallcap 100 over the same days
  Backtest:  win rate, average return per trade, profit factor, yearly return (SP list: last 2 years; growth list: all years)
  "How unusual": the chance of so few wins in this many trades if the backtest win rate were true (binomial)
  Verdict:   🟡 too early (under 20 closed trades) · 🟢 ready (profit factor ≥ 1.3 and at least 80% of the backtest's,
             return not behind the index) · 🔴 not working (profit factor under 1 and win rate 15+ points under the backtest)
             · 🟡 keep testing (anything in between)
Saved in data/report_card.json (with the daily equity of each strategy).
"""
from math import comb

import storage

FILE = "report_card.json"
MIN_TRADES = 20


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def chance_at_most(wins, n, p):
    """Chance of `wins` or fewer winners in n trades when each wins with probability p."""
    if not n or p is None:
        return None
    return round(sum(comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(0, wins + 1)) * 100, 1)


def _per_year(final, capital, years):
    if not final or not capital or not years:
        return None
    return round(((final / capital) ** (1 / years) - 1) * 100, 1)


def _idx_return(idx, since):
    try:
        t, c = idx["t"], idx["c"]
        i0 = next(i for i, d in enumerate(t) if d >= since)
        return round((c[-1] / c[i0] - 1) * 100, 1)
    except Exception:
        return None


def backtest_of(st, bt, ub):
    sid = st.get("id")
    if st.get("list") == "GROWTH":
        x = (ub.get("strategies") or {}).get(sid) or {}
        rep, p = x.get("report") or {}, x.get("period") or {}
        since = x.get("since") or rep.get("first")
        yrs = None
        if since and ub.get("as_of"):
            from datetime import date
            yrs = (date.fromisoformat(ub["as_of"][:10]) - date.fromisoformat(since[:10])).days / 365.25
        per_year = _per_year(p.get("final"), p.get("capital"), yrs)
        src = "growth list, all years"
    else:
        x = bt.get(sid) or {}
        rep, p = x.get("report") or {}, x.get("last2y") or {}
        per_year = _per_year(p.get("final"), p.get("capital"), 2)
        src = "SP list, last 2 years"
    if not rep:
        return None
    return {"win_rate": rep.get("win_rate"), "profit_factor": rep.get("profit_factor"), "avg_return_pct": rep.get("avg_return_pct"),
            "trades": rep.get("trades"), "per_year": per_year, "source": src}


def card(st, book, bt, ub, idx, today, eq_hist):
    sid = st["id"]
    cap = (book.get("capital") or {}).get(sid) or {}
    start = _f(cap.get("start")) or _f(st.get("capital")) or 1_000_000.0
    eq = _f(cap.get("equity")) or start
    closed = [t for t in book.get("closed") or [] if t.get("strategy") == sid]
    opn = [t for t in book.get("open") or [] if t.get("strategy") == sid]
    rets = [_f(t.get("pnl_pct")) for t in closed if _f(t.get("pnl_pct")) is not None]
    wins = [r for r in rets if r > 0]
    losses = [r for r in rets if r <= 0]
    gp = sum(t.get("pnl", 0) for t in closed if (t.get("pnl") or 0) > 0)
    gl = -sum(t.get("pnl", 0) for t in closed if (t.get("pnl") or 0) <= 0)
    hist = eq_hist.setdefault(sid, [])
    if not hist or hist[-1][0] != today:
        hist.append([today, round(eq, 2)])
    else:
        hist[-1][1] = round(eq, 2)
    peak, dd = start, 0.0
    for _, v in hist:
        peak = max(peak, v)
        dd = max(dd, (peak - v) / peak * 100)
    live = {"since": st.get("on_since") or "", "return_pct": round((eq / start - 1) * 100, 2), "equity": round(eq),
            "closed": len(closed), "wins": len(wins), "win_rate": round(len(wins) / len(rets) * 100, 1) if rets else None,
            "avg_win_pct": round(sum(wins) / len(wins), 2) if wins else None,
            "avg_loss_pct": round(sum(losses) / len(losses), 2) if losses else None,
            "avg_return_pct": round(sum(rets) / len(rets), 2) if rets else None,
            "profit_factor": round(gp / gl, 2) if gl > 0 else (None if not gp else 99.0),
            "max_drawdown_pct": round(dd, 1), "open": len(opn),
            "index_pct": _idx_return(idx, st.get("on_since") or today)}
    exp = backtest_of(st, bt, ub)
    unusual = chance_at_most(len(wins), len(rets), (exp or {}).get("win_rate", 0) / 100 if exp and exp.get("win_rate") else None)
    if len(rets) < MIN_TRADES:
        verdict, why = "early", f"Too early – {len(rets)} of {MIN_TRADES} closed trades needed for a fair verdict"
    else:
        pf, bpf = live["profit_factor"] or 0, (exp or {}).get("profit_factor") or 0
        wr, bwr = live["win_rate"] or 0, (exp or {}).get("win_rate") or 0
        idx_ok = live["index_pct"] is None or live["return_pct"] >= live["index_pct"]
        if pf >= 1.3 and (not bpf or pf >= 0.8 * bpf) and idx_ok:
            verdict, why = "ready", "Working like the backtest – can be considered for real money (start small)"
        elif pf < 1 and bwr and wr < bwr - 15:
            verdict, why = "bad", "Not working – losing money and winning far less often than the backtest"
        else:
            verdict, why = "keep", "Mixed – keep paper trading"
    return {"id": sid, "name": st.get("name", sid), "list": st.get("list"), "live": live, "backtest": exp,
            "unusual_pct": unusual, "verdict": verdict, "why": why}


def build(strat_cfg, book, bt, ub, idx, today, data=None):
    data = storage.load_json(FILE, {}) if data is None else data
    eq_hist = data.setdefault("equity", {})
    cards = [card(st, book, bt, ub, idx, today, eq_hist) for st in (strat_cfg.get("strategies") or [])
             if st.get("on") and st.get("id") in ((book.get("capital") or {}))]
    data.update({"as_of": today, "cards": cards})
    storage.save_json(FILE, data)
    return data
