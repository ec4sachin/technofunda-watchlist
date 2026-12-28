"""RS scanner (24 Dec 2026, Sacheen): smallcap leaders - the strongest smallcaps over BOTH 12 weeks and 52 weeks
(percentile rank among all smallcaps), near their 52-week high and above the 200-day EMA. Independent of the SP / DT / MR watchlists.

Universe = every listed small cap by SEBI / AMFI: ranked below 250 by 6-month average market cap (AMFI's half-yearly
list), with an average market cap of at least MIN_MCAP_CR. Prices = BSE daily price files (data/rs_days/, raw prices,
split / bonus gaps adjusted). Index = data/index_smallcap100.csv.

  12-week return  = close today / close 12 weeks (84 days) ago - 1      52-week return = same over 364 days
  RS 12w / 52w    = (1 + stock return) / (1 + Smallcap 100 return) - 1, in %  (above 0 = it beat the index)
  RS score        = average of the 12-week and 52-week percentile ranks, 1-99 (the list is sorted by it, strongest first)
  Percentile 12w / 52w = rank of the stock's return among all smallcaps measured (1-99; 99 = top 1%) - shown on the website
Leaders only (28 Dec 2026): 12-week percentile >= 85, 52-week percentile >= 90, within 30% of the 52-week high, above the 200 EMA.
Result: data/rs_scan.json."""
import csv
import io
import os
from datetime import datetime, timedelta

import bhav
import market
import prices
import storage
import universe

MIN_MCAP_CR = 500          # Sacheen 24 Dec 2026: "All smallcaps ... above ₹500 cr"
SMALL_FROM_RANK = 251      # SEBI: 1-100 large, 101-250 mid, 251+ small
DAY_DIR = "rs_days"
DAYS_BACK = 420            # calendar days of BSE files kept (52 weeks + room for the 200 EMA)
FILES_PER_RUN = 150        # the first fill takes 2 runs, then 1 file a day
# Leaders only (Sacheen 28 Dec 2026, was +20% / +40% vs the index on 25 Dec): 12-week return percentile at least 85 and
# 52-week return percentile at least 90 among all smallcaps (works in bull and bear markets), price within 30% of the
# 52-week high and above the 200 EMA
MIN_P12, MIN_P52, MAX_FROM_HIGH = 80, 85, 30.0   # 80 / 85 from 28 Dec 2026 (was 85 / 90 earlier that day)
MIN_VALUE_CR = 0.5   # 28 Dec 2026: average daily traded value (20 days) at least Rs 0.5 cr
AMFI_FILE = "amfi_mcap.json"
OUT = "rs_scan.json"
URLS = ["https://portal.amfiindia.com/spages/AverageMarketCapitalization{d}.xlsx",
        "https://www.amfiindia.com/Themes/Theme1/downloads/AverageMarketCapitalization{d}.xlsx",
        "https://portal.amfiindia.com/spages/AverageMarketCapitalization{d}.xls"]


def _periods(today):
    """AMFI half-year list dates, newest first: 31Dec / 30Jun (published early Jan / Jul)."""
    y = int(today[:4])
    out = []
    for yy in (y, y - 1, y - 2):
        out += [f"31Dec{yy}", f"30Jun{yy}"]
    ok = []
    for p in out:
        d = datetime.strptime(p, "%d%b%Y")
        if d + timedelta(days=5) <= datetime.strptime(today, "%Y-%m-%d"):
            ok.append(p)
    return ok


def parse_amfi(content):
    """AMFI 'Average Market Capitalization' Excel -> [{name, isin, bse, nse, mcap, rank, cat}] (rank 1 = largest)."""
    import pandas as pd
    raw = pd.read_excel(io.BytesIO(content), header=None)
    hdr = None
    for i in range(min(15, len(raw))):
        cells = [str(x).strip().lower() for x in raw.iloc[i].tolist()]
        if any("isin" in c for c in cells):
            hdr = i
            break
    if hdr is None:
        return []
    cols = [str(x).strip().lower() for x in raw.iloc[hdr].tolist()]

    def col(*keys, avoid=()):
        for j, c in enumerate(cols):
            if all(k in c for k in keys) and not any(a in c for a in avoid):
                return j
        return None
    ci, cn, cb, cs = col("isin"), col("company"), col("bse", "symbol"), col("nse", "symbol")
    cm = col("average of all") if col("average of all") is not None else col("average", "all")
    cc = col("categor")
    if ci is None or cm is None:
        return []
    out = []
    for _, r in raw.iloc[hdr + 1:].iterrows():
        isin = str(r.iloc[ci]).strip().upper()
        try:
            mc = float(str(r.iloc[cm]).replace(",", ""))
        except ValueError:
            continue
        if len(isin) != 12 or not isin.startswith("IN") or mc != mc:
            continue
        g = lambda j: "" if j is None or str(r.iloc[j]) == "nan" else str(r.iloc[j]).strip()  # noqa: E731
        out.append({"name": g(cn), "isin": isin, "bse": g(cb), "nse": g(cs).upper(), "mcap": round(mc, 1), "cat": g(cc)})
    out.sort(key=lambda x: -x["mcap"])
    for i, x in enumerate(out, 1):
        x["rank"] = i
    return out


def amfi_list(today, session):
    """The newest AMFI list (downloaded once per half-year, kept in data/amfi_mcap.json)."""
    have = storage.load_json(AMFI_FILE, {}) or {}
    for p in _periods(today):
        if have.get("period") == p:
            return have
        if p in (have.get("tried") or {}).get(today, []):
            continue
        for u in URLS:
            try:
                r = session.get(u.format(d=p), headers=bhav.UA, timeout=60)
            except Exception:
                continue
            if r.status_code == 200 and len(r.content) > 10000:
                try:
                    rows = parse_amfi(r.content)
                except Exception:
                    rows = []
                if len(rows) > 1000:
                    data = {"period": p, "url": u.format(d=p), "count": len(rows), "rows": rows, "got": today}
                    storage.save_json(AMFI_FILE, data)
                    return data
        have.setdefault("tried", {}).setdefault(today, []).append(p)
        if have.get("rows"):          # an older list we already have is better than nothing
            have["tried"] = {today: have["tried"][today]}
            storage.save_json(AMFI_FILE, have)
            return have
    return have if have.get("rows") else None


def smallcaps(am):
    return [x for x in am["rows"] if x["rank"] >= SMALL_FROM_RANK and x["mcap"] >= MIN_MCAP_CR]


def _close_on(t, c, day):
    """Close on the last trading day on or before `day` (t sorted dates)."""
    import bisect
    i = bisect.bisect_right(t, day) - 1
    return c[i] if i >= 0 else None


def ema(vals, n=200):
    k, e = 2 / (n + 1), None
    for v in vals:
        e = v if e is None else v * k + e * (1 - k)
    return e


def measure(t, c, it, ic, h=None):
    """Stock dates/closes t, c and index dates/closes it, ic -> numbers, or None if too little history.
    Both are measured up to the same day (the earlier of the two last days)."""
    if len(t) < 200:
        return None
    last = min(t[-1], it[-1])
    d12 = (datetime.strptime(last, "%Y-%m-%d") - timedelta(days=84)).strftime("%Y-%m-%d")
    d52 = (datetime.strptime(last, "%Y-%m-%d") - timedelta(days=364)).strftime("%Y-%m-%d")
    if t[0] > d52:
        return None                       # listed less than 52 weeks ago
    p, p12, p52 = _close_on(t, c, last), _close_on(t, c, d12), _close_on(t, c, d52)
    i0, i12, i52 = _close_on(it, ic, last), _close_on(it, ic, d12), _close_on(it, ic, d52)
    if not all([p, p12, p52, i0, i12, i52]):
        return None
    s12, s52, x12, x52 = p / p12 - 1, p / p52 - 1, i0 / i12 - 1, i0 / i52 - 1
    e = ema(c, 200)
    rs12, rs52 = ((1 + s12) / (1 + x12) - 1) * 100, ((1 + s52) / (1 + x52) - 1) * 100
    hi = max(x for d, x in zip(t, h or c) if d52 < d <= last)
    return {"close": round(p, 2), "ema200": round(e, 2), "above_ema_pct": round((p / e - 1) * 100, 1),
            "high52": round(hi, 2), "from_high_pct": round((1 - p / hi) * 100, 1) if hi else None,
            "r12": round(s12 * 100, 1), "r52": round(s52 * 100, 1), "rs12": round(rs12, 1), "rs52": round(rs52, 1),
            "score": round((rs12 + rs52) / 2, 1), "date": last}


def percentile(sorted_vals, v):
    """1-99: share of the stocks with a lower value (99 = stronger than 99% of all smallcaps)."""
    import bisect
    n = len(sorted_vals)
    if n < 2:
        return None
    below = bisect.bisect_left(sorted_vals, v)
    return max(1, min(99, round(below / (n - 1) * 98 + 1)))


def leader(m):
    """m must carry p12 / p52 (percentiles among all smallcaps measured)."""
    return ((m.get("p12") or 0) >= MIN_P12 and (m.get("p52") or 0) >= MIN_P52 and m["close"] > m["ema200"]
            and m.get("from_high_pct") is not None and m["from_high_pct"] <= MAX_FROM_HIGH
            and (m.get("value_cr") is None or m["value_cr"] >= MIN_VALUE_CR))


def series(days):
    """{date: (o, h, l, c, v)} raw BSE candles -> (dates, closes, volumes, highs) with split / bonus gaps adjusted."""
    ds = sorted(days)
    rows = [list(days[d]) for d in ds]
    universe._raw_adjust(rows)
    return ds, [r[3] for r in rows], [r[4] for r in rows], [max(r[1], r[3]) for r in rows]


def run(today, session=None):
    import requests
    s = session or requests.Session()
    prev = storage.load_json(OUT, {}) or {}
    am = amfi_list(today, s)
    if not am:
        return {"error": "AMFI market-cap list could not be downloaded"}
    small = smallcaps(am)
    # ISIN -> BSE code from the latest BSE price file
    ex = bhav.Exchange("BSE", bhav.BSE_URLS, s)
    now = datetime.now(prices.IST).replace(tzinfo=None)
    rows = None
    for k in range(1, 8):
        d = now - timedelta(days=k)
        if d.weekday() < 5:
            rows = ex.day(d)
            if rows:
                break
    if not rows:
        return {"error": "BSE price file could not be downloaded"}
    by_isin = {}
    for r in rows:
        if r.get("isin") and str(r.get("code", "")).isdigit():
            by_isin.setdefault(r["isin"], r)
    want = {}
    for x in small:
        r = by_isin.get(x["isin"])
        if r:
            want[r["code"]] = {**x, "code": r["code"], "bse_sym": r.get("symbol", "")}
    days = universe._bse_days(sorted(want), s, limit=FILES_PER_RUN, day_dir=DAY_DIR, days_back=DAYS_BACK)
    try:
        idx = market.history() or market.cached() or {}     # fresh (Yahoo / NSE): has today's close in the evening run
    except Exception:
        idx = market.cached() or {}
    it, ic = idx.get("t") or [], idx.get("c") or []
    if not it:
        return {"error": "Smallcap 100 index closes missing"}
    since = {x["code"]: x.get("since", today) for x in prev.get("stocks") or []}
    i_last = it[-1]
    d12 = (datetime.strptime(i_last, "%Y-%m-%d") - timedelta(days=84)).strftime("%Y-%m-%d")
    d52 = (datetime.strptime(i_last, "%Y-%m-%d") - timedelta(days=364)).strftime("%Y-%m-%d")
    ix = {"date": i_last, "r12": round((ic[-1] / _close_on(it, ic, d12) - 1) * 100, 1),
          "r52": round((ic[-1] / _close_on(it, ic, d52) - 1) * 100, 1)}
    out, measured, short, allm = [], 0, 0, []
    for code, x in want.items():
        dd = days.get(code)
        if not dd:
            continue
        t, c, v, hs = series(dd)
        if t[-1] < (datetime.strptime(i_last, "%Y-%m-%d") - timedelta(days=10)).strftime("%Y-%m-%d"):
            continue                       # not traded lately
        m = measure(t, c, it, ic, hs)
        if m is None:
            short += 1
            continue
        measured += 1
        val = sum(cc * vv for cc, vv in zip(c[-20:], v[-20:])) / max(1, len(c[-20:])) / 1e7
        allm.append({"code": code, "nse": x.get("nse", ""), "bse_sym": x.get("bse_sym", ""), "name": x["name"],
                     "mcap": x["mcap"], "amfi_rank": x["rank"], "value_cr": round(val, 2),
                     "since": since.get(code, today), **m})
    # percentile rank (1-99) of the 12-week and 52-week return among ALL smallcaps measured today (28 Dec 2026)
    for key, pk in (("r12", "p12"), ("r52", "p52")):
        vals = sorted(m[key] for m in allm)
        for z in allm:
            z[pk] = percentile(vals, z[key])
    out = [z for z in allm if leader(z)]
    for z in out:   # RS score = average of the two percentiles (28 Dec 2026, was the average of the two outperformance %)
        z["score"] = round(((z.get("p12") or 0) + (z.get("p52") or 0)) / 2, 1)
    out.sort(key=lambda z: (-z["score"], -z["p12"] if z.get("p12") is not None else 0, -z["rs12"]))
    for i, z in enumerate(out, 1):
        z["rank"] = i
    old = {x["code"] for x in prev.get("stocks") or []}
    new = {x["code"] for x in out}
    res = {"as_of": today, "index": ix, "rules": {"p12": MIN_P12, "p52": MIN_P52, "from_high": MAX_FROM_HIGH, "value_cr": MIN_VALUE_CR}, "amfi_period": am.get("period"), "smallcaps": len(small), "with_bse": len(want),
           "measured": measured, "too_short": short, "count": len(out),
           "complete": len(days) >= 0.8 * len(want), "stocks": out,
           "dropped": [{"code": x["code"], "name": x["name"]} for x in prev.get("stocks") or [] if x["code"] not in new][:50] if prev.get("as_of") != today else prev.get("dropped", []),
           "new_today": sorted(new - old) if prev.get("as_of") != today else prev.get("new_today", [])}
    storage.save_json(OUT, res)
    return res


def charts_for(codes):
    """{code: {t, o, h, l, c, v}} from the saved BSE day files (data/rs_days/), split / bonus gaps adjusted.
    Used by the RS Smart Switch strategy (28 Dec 2026)."""
    import glob
    codes = set(codes)
    days = {}
    for f in sorted(glob.glob(os.path.join(storage.DATA, DAY_DIR, "*.csv"))):
        ds = os.path.basename(f)[:-4]
        if len(ds) != 10:
            continue
        with open(f, encoding="utf-8") as fh:
            for row in csv.reader(fh):
                if len(row) < 6 or row[0] not in codes:
                    continue
                try:
                    days.setdefault(row[0], {})[ds] = tuple(float(x) for x in row[1:6])
                except ValueError:
                    pass
    out = {}
    for code, dd in days.items():
        ds = sorted(dd)
        rr = [list(dd[d]) for d in ds]
        universe._raw_adjust(rr)
        o, h, l, c, v = (list(z) for z in zip(*rr))
        out[code] = {"t": ds, "o": o, "h": h, "l": l, "c": c, "v": v}
    return out

