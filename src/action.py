"""Today's Action (2 Dec 2026): what to do today, in one place – the Today tab of the dashboard and a Telegram message
before the market opens (Mon-Fri, with the morning health check).

  1. Ready to buy today: Smart Switch (main strategy, SP list) setups, best Overall rank first – buy-stop price, stop,
     quantity for the paper capital
  2. Open trades that need attention: price within 3% of the stop, or above the first target; trades closed in the last run
  3. List changes of the last run: added to SP, SP -> DT, back to SP, removed
  4. New results / news: catalyst notes written yesterday or today
"""
from datetime import datetime, timedelta, timezone

import storage

IST = timezone(timedelta(hours=5, minutes=30))
MAIN = "switch"           # Smart Switch: the main candidate for real money
TOP = 5


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def build(book=None, run=None, cat=None, rank=None, today=None):
    book = storage.load_json("strategy_trades.json", {}) if book is None else book
    run = storage.load_json("last_run.json", {}) if run is None else run
    cat = storage.load_json("catalysts.json", {}) if cat is None else cat
    rank = (storage.load_json("overall_rank.json", {}) if rank is None else rank).get("stocks", {})
    today = today or datetime.now(IST).date()
    buy = []
    for x in ((book.get("setups") or {}).get(MAIN) or [])[:TOP]:
        o = rank.get(x["symbol"]) or {}
        buy.append({"symbol": x["symbol"], "name": x.get("name") or x["symbol"], "buy_above": x["buy_above"],
                    "max_open": x.get("max_open"), "stop": x["stop"], "qty": x["qty"], "amount": x["amount"],
                    "risk_pct": x.get("risk_pct"), "add": x.get("add"), "rank": o.get("rank"), "score": o.get("score")})
    watch = []
    for t in book.get("open") or []:
        if t.get("strategy") != MAIN or t.get("status") != "open":
            continue
        ltp, stop, entry, tgt = _f(t.get("ltp")), _f(t.get("stop")), _f(t.get("entry")), _f(t.get("target"))
        if not ltp or not stop:
            continue
        gain = (ltp / entry - 1) * 100 if entry else None
        if (ltp - stop) / ltp * 100 <= 3:
            watch.append({**_tr(t, ltp, gain), "why": f"near stop ₹{stop:g} ({(ltp - stop) / ltp * 100:.1f}% away)"})
        elif tgt and ltp >= tgt:
            watch.append({**_tr(t, ltp, gain), "why": f"above first target ₹{tgt:g}"})
    last_day = max((c.get("closed_on") or "" for c in book.get("closed") or []), default="")
    closed = [{"name": c.get("name") or c["symbol"], "symbol": c["symbol"], "pnl_pct": c.get("pnl_pct"),
               "why": ((c.get("exits") or [{}])[-1].get("reason") or "")}
              for c in book.get("closed") or [] if c.get("strategy") == MAIN and c.get("closed_on") == last_day and last_day >= str(today - timedelta(days=4))]
    since = str(today - timedelta(days=1))
    news = [{"symbol": s, "text": (k.get("text") or "").replace("==", "")[:140]} for s, k in cat.items()
            if str(k.get("date") or "") >= since and k.get("text")]
    ch = {k: [x[1] if isinstance(x, (list, tuple)) and len(x) > 1 else str(x) for x in (run.get(k) or [])]
          for k in ("added", "to_dt", "to_sp", "removed")}
    return {"buy": buy, "watch": watch, "closed": closed, "news": news[:8], "news_count": len(news), "changes": ch,
            "run_at": run.get("run_at", "")}


def _tr(t, ltp, gain):
    return {"name": t.get("name") or t["symbol"], "symbol": t["symbol"], "ltp": ltp, "gain_pct": None if gain is None else round(gain, 1)}


def message(a=None, names=None):
    a = a or build()
    L = [f"📋 <b>Today's Action – {datetime.now(IST):%a %d %b}</b>"]
    if a["buy"]:
        L.append("🟢 <b>Ready to buy</b> (Smart Switch, best rank first):")
        for i, x in enumerate(a["buy"], 1):
            rk = f" · rank #{x['rank']}" if x.get("rank") else ""
            add = " (add)" if x.get("add") else ""
            L.append(f"{i}. <b>{x['name']}</b>{add}{rk} – buy above ₹{x['buy_above']:g}, stop ₹{x['stop']:g}, "
                     f"{x['qty']} sh (₹{x['amount']:,.0f})")
    else:
        L.append("🟢 No stock is ready to buy today.")
    if a["watch"]:
        L.append("⚠ <b>Open trades to watch</b>:")
        L += [f"• {x['name']} ₹{x['ltp']:g} ({x['gain_pct']:+.1f}%) – {x['why']}" for x in a["watch"]]
    if a["closed"]:
        L.append("🔚 <b>Closed in the last run</b>: " + ", ".join(f"{x['name']} ({(x['pnl_pct'] or 0):+.1f}%)" for x in a["closed"]))
    c = a["changes"]
    parts = [f"{len(c[k])} {w}" for k, w in (("added", "added to SP"), ("to_dt", "moved to DT"), ("to_sp", "back to SP"), ("removed", "removed")) if c.get(k)]
    if parts:
        L.append("🔄 List changes: " + ", ".join(parts))
    if a["news_count"]:
        L.append(f"📰 {a['news_count']} new results / news notes – see the Today tab")
    L.append("Paper trading only · details: dashboard → Today tab")
    return "\n".join(L)
