"""Strategy comparison on the stocks of the Nifty Smallcap 250 and Nifty Midcap 150 (asked 28 Nov 2026).

Run by .github/workflows/index_test.yml ("Index Strategy Test" button). Nothing live is changed:
it only writes data/index_strategy_test.json.

Every strategy uses the same money rules (₹10 lakh, 12% of the money per trade, smallest stop first when cash is short,
0.2% cost each side, no add-on) and the same exits as your Swing Strategy unless the name says Positional / Smart Switch:
stop 1% below the setup low (never more than 6% below the buy), 50% at +20%, rest on the EMA 10 trail, 10-day time stop.
Only the ENTRY rule changes:
  tight_*      your current rule: EMA 10>20>50>200, 5-candle range <= 6%, buy 1% above the high (gap limit 5%)
  donchian20   new 20-day closing high with volume >= 1.5x its 20-day average, price above EMA 50 and EMA 200
  pullback20   uptrend EMA 10>20>50>200, the candle dips to EMA 20 (low within 1%), closes above EMA 20 and green
  minervini    trend template (price > SMA 50 > 150 > 200, SMA 200 rising, 30%+ above the 52w low, within 25% of the
               52w high, 6-month rise >= 30%) + a 10-candle base <= 10% wide, buy 1% above its high
  rsi2         price above EMA 200 and 2-day RSI below 10: buy at the next open (short dip in an uptrend)
  nr7          uptrend EMA 10>20>50>200 and the narrowest candle of the last 7: buy 1% above its high
Note: the stock lists are TODAY's index members, so old results look better than real life (survivorship).
"""
import csv
import io
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import requests  # noqa: E402

import market  # noqa: E402
import storage  # noqa: E402
import strategy as stg  # noqa: E402
import universe  # noqa: E402

OUT = "index_strategy_test.json"
INDEXES = {
    "smallcap250": ("Nifty Smallcap 250", "ind_niftysmallcap250list.csv"),
    "midcap150": ("Nifty Midcap 150", "ind_niftymidcap150list.csv"),
}
URLS = ("https://niftyindices.com/IndexConstituent/{f}", "https://nsearchives.nseindia.com/content/indices/{f}",
        "https://archives.nseindia.com/content/indices/{f}")
CAPITAL, PCT, RANK = 1_000_000.0, 12.0, "low_risk"


# ------------------------------------------------------------------ stock lists
def members(key):
    """[(symbol, name, nse, bse)] of the index from NSE (saved to data/index_lists/ as a fallback)."""
    name, f = INDEXES[key]
    s = requests.Session()
    s.headers.update(market.UA)
    s.headers.update({"Referer": "https://www.niftyindices.com/indices/equity/broad-based-indices"})
    text = None
    for u in URLS:
        try:
            r = s.get(u.format(f=f), timeout=30)
            if r.ok and "Symbol" in r.text[:500]:
                text = r.text
                break
            print("List", u.format(f=f), "->", r.status_code)
        except Exception as e:
            print("List", u.format(f=f), "failed:", e)
    path = os.path.join(storage.DATA, "index_lists", f)
    if text:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8").write(text)
    elif os.path.exists(path):
        text = open(path, encoding="utf-8").read()
    if not text:   # NSE website API (needs the cookies of the home page first)
        api = {"smallcap250": "NIFTY SMALLCAP 250", "midcap150": "NIFTY MIDCAP 150"}[key]
        try:
            s.headers.update({"Accept": "application/json,text/html,*/*", "Accept-Language": "en-US,en;q=0.9",
                              "Referer": "https://www.nseindia.com/market-data/live-equity-market"})
            s.get("https://www.nseindia.com/", timeout=30)
            s.get("https://www.nseindia.com/market-data/live-equity-market", timeout=30)
            r = s.get("https://www.nseindia.com/api/equity-stockIndices", params={"index": api}, timeout=30)
            print("NSE API ->", r.status_code)
            data = r.json().get("data", []) if r.ok else []
            rows = [(d["symbol"], (d.get("meta") or {}).get("companyName") or d["symbol"]) for d in data
                    if d.get("symbol") and d.get("priority", 0) == 0 and d["symbol"] != api]
            if rows:
                text = "Company Name,Industry,Symbol,Series,ISIN Code\n" + "\n".join(
                    f'"{n}",,{sym},EQ,' for sym, n in rows)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w", encoding="utf-8").write(text)
        except Exception as e:
            print("NSE API failed:", e)
    if not text:
        return []
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        sym = row.get("Symbol")
        if sym and row.get("Series", "EQ") in ("EQ", "BE", ""):
            out.append((sym, row.get("Company Name", sym), sym, ""))
    return out


# ------------------------------------------------------------------ extra indicators (computed once per stock)
def _extra(df):
    x = getattr(df, "_x", None)
    if x is not None:
        return x
    c = pd.Series(df.c)
    d = c.diff()
    up, dn = d.clip(lower=0), (-d).clip(lower=0)
    rs = up.ewm(alpha=1 / 2, adjust=False).mean() / dn.ewm(alpha=1 / 2, adjust=False).mean().replace(0, np.nan)
    x = {"sma50": c.rolling(50).mean().to_numpy(), "sma150": c.rolling(150).mean().to_numpy(),
         "sma200": c.rolling(200).mean().to_numpy(), "rsi2": (100 - 100 / (1 + rs)).fillna(100).to_numpy(),
         "v20": pd.Series(df.v).rolling(20).mean().shift(1).to_numpy(),
         "hh20": pd.Series(df.h).rolling(20).max().shift(1).to_numpy(), "rng": df.h - df.l}
    df._x = x
    return x


def _plan(df, i, res, low, above, gap, at_open=False):
    price = float(df.c[i])
    trig = 0.0 if at_open else round(res * (1 + above), 2)
    entry = float(df.c[i]) if at_open else trig
    stop = stg.stop_of(low, entry)
    rng = (res - low) / price * 100
    return {"score": stg._scores(df, i, entry, stop, rng), "trigger": trig, "above_pct": round(above * 100, 2),
            "max_gap": None if at_open else gap, "stop": round(stop, 2), "base_low": round(low, 2),
            "resistance": round(res, 2), "r42": None, "room": None, "range_pct": round(rng, 1),
            "base_from": df.index[i], "base_to": df.index[i]}


def _uptrend(df, i):
    return df.e10[i] > df.e20[i] > df.e50[i] > df.e200[i]


def setup_donchian20(df, i, above=0.01, gap=0.05):
    if i < 220 or not df.real[i]:
        return None
    x = _extra(df)
    if not (df.c[i] > x["hh20"][i] and df.c[i] > df.e50[i] > df.e200[i]):
        return None
    if not (x["v20"][i] == x["v20"][i] and df.v[i] >= 1.5 * x["v20"][i]):
        return None
    return _plan(df, i, float(df.h[i]), float(df.l[i]), above, gap)


def setup_pullback20(df, i, above=0.01, gap=0.05):
    if i < 220 or not df.real[i] or not _uptrend(df, i):
        return None
    if not (df.l[i] <= df.e20[i] * 1.01 and df.c[i] > df.e20[i] and df.c[i] > df.o[i]):
        return None
    return _plan(df, i, float(df.h[i]), float(df.l[i - 2:i + 1].min()), above, gap)


def setup_minervini(df, i, above=0.01, gap=0.05):
    if i < 260 or not df.real[i - 9:i + 1].all():
        return None
    x = _extra(df)
    c = float(df.c[i])
    s50, s150, s200 = x["sma50"][i], x["sma150"][i], x["sma200"][i]
    if not (c > s50 > s150 > s200 and s200 > x["sma200"][i - 21]):
        return None
    lo52, hi52 = float(df.l[i - 249:i + 1].min()), float(df.h[i - 249:i + 1].max())
    if not (c >= lo52 * 1.30 and c >= hi52 * 0.75 and c >= float(df.c[i - 126]) * 1.30):
        return None
    res, low = float(df.h[i - 9:i + 1].max()), float(df.l[i - 9:i + 1].min())
    if (res - low) > 0.10 * c or c < res * 0.97:
        return None
    return _plan(df, i, res, low, above, gap)


def setup_rsi2(df, i, above=0.01, gap=0.05):
    if i < 220 or not df.real[i]:
        return None
    x = _extra(df)
    if not (df.c[i] > df.e200[i] and x["rsi2"][i] < 10):
        return None
    return _plan(df, i, float(df.c[i]), float(df.c[i]) * 0.94, above, gap, at_open=True)


def setup_nr7(df, i, above=0.01, gap=0.05):
    if i < 220 or not df.real[i - 6:i + 1].all() or not _uptrend(df, i):
        return None
    x = _extra(df)
    if x["rng"][i] > x["rng"][i - 6:i + 1].min():
        return None
    return _plan(df, i, float(df.h[i]), float(df.l[i]), above, gap)


TESTS = [  # (id, name, entry setup or None = your current rule, exit type)
    ("tight_swing", "Tight-base breakout · Swing exits (your Swing Strategy)", None, "swing"),
    ("tight_switch", "Tight-base breakout · Smart Switch exits (your Smart Switch)", None, "switch"),
    ("tight_positional", "Tight-base breakout · Positional exits (your Positional)", None, "positional"),
    ("donchian20", "20-day high breakout with volume", setup_donchian20, "swing"),
    ("pullback20", "Pullback to EMA 20 in an uptrend", setup_pullback20, "swing"),
    ("minervini", "Minervini trend template + base breakout", setup_minervini, "swing"),
    ("rsi2", "RSI(2) dip buy above EMA 200", setup_rsi2, "swing"),
    ("nr7", "NR7 (narrowest candle) breakout in an uptrend", setup_nr7, "swing"),
]


def run_test(setup, exit_type, charts, names, syms, mood):
    st = {"id": "t", "name": "test", "type": exit_type, "list": "SP", "capital": CAPITAL, "pct": PCT, "rank": RANK}
    keep = (stg.swing_setup, stg.ADD_ON)
    try:
        if setup is not None:
            stg.swing_setup = setup
        stg.ADD_ON = False
        return stg.backtest(st, charts, names, syms, mood=mood)
    finally:
        stg.swing_setup, stg.ADD_ON = keep


def summarise(trades, today, first_year, now_year):
    since = f"{first_year}-01-01"
    p = stg.portfolio(trades, since, capital=CAPITAL, pct=PCT, rank=RANK)
    d2 = f"{int(today[:4]) - 2}{today[4:]}"
    l2 = stg.portfolio(trades, d2, capital=CAPITAL, pct=PCT, rank=RANK)
    years = {y: stg.portfolio(trades, f"{y}-01-01", f"{y + 1}-01-01", capital=CAPITAL, pct=PCT, rank=RANK)["return_pct"]
             for y in range(first_year, now_year + 1)}
    rep = stg.report([t for t in trades if t["entry_date"] >= since])
    yrs = max(0.5, (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(since, "%Y-%m-%d")).days / 365.25)
    cagr = ((1 + p["return_pct"] / 100) ** (1 / yrs) - 1) * 100 if p["return_pct"] > -100 else -100
    return {"return_pct": p["return_pct"], "cagr_pct": round(cagr, 1), "max_drawdown_pct": p["max_drawdown_pct"],
            "trades": p["trades"], "skipped": p["skipped"], "win_rate": p["win_rate"],
            "profit_factor": rep.get("profit_factor"), "avg_return_pct": rep.get("avg_return_pct"),
            "avg_hold_days": rep.get("avg_hold_days"), "last2y": l2["return_pct"], "last2y_dd": l2["max_drawdown_pct"],
            "loss_years": sum(1 for r in years.values() if r < 0), "worst_year": min(years.values()) if years else None,
            "by_year": years}


def main():
    t0 = time.time()
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    today = now.strftime("%Y-%m-%d")
    hist = market.history()
    mood = market.Mood(hist) if hist else None
    out = {"as_of": today, "note": __doc__, "capital": CAPITAL, "pct": PCT, "rank": RANK, "tests": {k: n for k, n, _, _ in TESTS},
           "indexes": {}}
    for key, (iname, _) in INDEXES.items():
        stocks = members(key)
        print(f"{iname}: {len(stocks)} stocks")
        if not stocks:
            out["indexes"][key] = {"name": iname, "error": "Could not download the index member list"}
            continue
        charts = universe._yahoo(stocks, "max")
        names = {s: n for s, n, _, _ in stocks}
        syms = sorted(charts)
        start = min((h["t"][0] for h in charts.values() if h.get("t")), default=today)
        first_year = max(int(start[:4]) + 1, now.year - 9)
        res = {"name": iname, "stocks": len(stocks), "with_prices": len(syms), "since": f"{first_year}-01-01",
               "missing": [s for s, _, _, _ in stocks if s not in charts][:100], "results": {}}
        for tid, tname, setup, etype in TESTS:
            t1 = time.time()
            trades = run_test(setup, etype, charts, names, syms, mood)
            res["results"][tid] = summarise(trades, today, first_year, now.year)
            print(f"  {tname}: {res['results'][tid]['return_pct']}% ({time.time() - t1:.0f}s)")
        out["indexes"][key] = res
    out["seconds"] = round(time.time() - t0)
    storage.save_json(OUT, out)
    print("Saved", OUT, f"in {out['seconds']}s")


if __name__ == "__main__":
    main()
