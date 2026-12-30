"""Step 4 - daily close vs 200-day EMA.

Prices come from Yahoo Finance first. Many BSE and SME stocks are missing on Yahoo,
so for those the price history is taken from Screener.in's own price chart instead,
and the 200-day EMA is calculated from it.
"""
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests
import yfinance as yf

import storage

SCREENER_CHART = "https://www.screener.in/api/company/{cid}/chart/?q=Price-DMA50-DMA200-Volume&days={days}"
# Screener sends weekly prices for long periods, so shorter periods are tried until daily prices come back
SCREENER_DAYS = (730, 500, 365)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/128.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "X-Requested-With": "XMLHttpRequest",
}


def yahoo_ticker(code, override=""):
    if override:
        return override
    return f"{code}.BO" if str(code).isdigit() else f"{code}.NS"


def _r(v):
    return None if v is None or pd.isna(v) else round(float(v), 2)


def _payload(df):
    """Full daily history for the dashboard chart: dates + open/high/low/close/volume (o/h/l only when known)."""
    out = {"t": [pd.Timestamp(d).strftime("%Y-%m-%d") for d in df.index], "c": [_r(v) for v in df["Close"]]}
    if all(k in df for k in ("Open", "High", "Low")):
        out.update(o=[_r(v) for v in df["Open"]], h=[_r(v) for v in df["High"]], l=[_r(v) for v in df["Low"]])
    if "Volume" in df:
        out["v"] = [None if pd.isna(v) else int(v) for v in df["Volume"]]
    return out


IST = timezone(timedelta(hours=5, minutes=30))


def _now():
    return datetime.now(IST)


def _drop_unfinished_day(df):
    """During market hours the newest row is today's unfinished candle: SP/DT must use real closes only."""
    if df.empty:
        return df
    now = _now()
    last = pd.Timestamp(df.index[-1])
    if last.date() == now.date() and now.hour * 60 + now.minute < 15 * 60 + 35:   # market closes 3:30 PM (3:40 PM chart update)
        return df.iloc[:-1]
    return df


# Split / bonus ratios (old price / new price): 2 = 1:1 bonus or 1:2 split, 5 = 1:5 split, 2.5 = 3:2 bonus ...
_FACTORS = sorted({round(p / q, 4) for q in range(1, 6) for p in range(q + 1, 101) if p / q >= 1.6})


def _snap(r1, r2=None, tol=0.03):
    """The simplest split ratio between the open-based and close-based jump (whole numbers first, then halves ...)."""
    lo, hi = min(r1, r2 or r1) * (1 - tol), max(r1, r2 or r1) * (1 + tol)
    mid = (lo * hi) ** 0.5
    for q in range(1, 6):
        hits = [p / q for p in range(q + 1, 101 * q) if lo <= p / q <= hi and p / q >= 1.6]
        if hits:
            return round(min(hits, key=lambda f: abs(f - mid)), 4)
    return None


def adjust_corporate_actions(df):
    """Fix prices that were not adjusted for a split / bonus (one big overnight jump that matches a split ratio:
    all older prices are divided by that ratio) and single bad price days (a jump that comes straight back).
    Returns (df, notes)."""
    df = df.copy()
    for col in ("Open", "High", "Low", "Close", "Volume"):
        if col in df:
            df[col] = df[col].astype(float)   # whole-number volumes would break the split correction
    has_o = "Open" in df and df["Open"].notna().any()
    notes = []
    c = df["Close"].to_numpy(dtype=float).copy()
    i = 1
    while i < len(df):
        prev, cur = c[i - 1], c[i]
        if not (prev > 0 and cur > 0) or 1 / 1.6 < cur / prev < 1.6:
            i += 1
            continue
        # one bad day: the next close is back near the old price
        if i + 1 < len(df) and c[i + 1] > 0 and abs(c[i + 1] / prev - 1) < 0.25:
            for col in ("Open", "High", "Low", "Close"):
                if col in df:
                    df.iloc[i, df.columns.get_loc(col)] = prev
            c[i] = prev
            notes.append(f"{df.index[i]}: bad price day ignored")
            i += 1
            continue
        if i == len(df) - 1 and not (has_o and pd.notna(df["Open"].iloc[i]) and df["Open"].iloc[i] > 0):
            break   # newest day, close only: one price can't prove a split (it may be a bad tick)
        o = float(df["Open"].iloc[i]) if has_o and pd.notna(df["Open"].iloc[i]) and df["Open"].iloc[i] > 0 else cur
        f = _snap(prev / o, prev / cur) if prev > o and prev > cur else None
        g = _snap(o / prev, cur / prev) if o > prev and cur > prev else None
        if f:      # split / bonus: older prices divided by f
            for col in ("Open", "High", "Low", "Close"):
                if col in df:
                    df.iloc[:i, df.columns.get_loc(col)] = df.iloc[:i, df.columns.get_loc(col)] / f
            if "Volume" in df:
                df.iloc[:i, df.columns.get_loc("Volume")] = df.iloc[:i, df.columns.get_loc("Volume")] * f
            c[:i] = c[:i] / f
            notes.append(f"{df.index[i]}: split/bonus 1:{f:g} adjusted")
        elif g:    # share consolidation (reverse split): older prices multiplied
            for col in ("Open", "High", "Low", "Close"):
                if col in df:
                    df.iloc[:i, df.columns.get_loc(col)] = df.iloc[:i, df.columns.get_loc(col)] * g
            if "Volume" in df:
                df.iloc[:i, df.columns.get_loc("Volume")] = df.iloc[:i, df.columns.get_loc("Volume")] / g
            c[:i] = c[:i] * g
            notes.append(f"{df.index[i]}: consolidation {g:g}:1 adjusted")
        i += 1
    return df, notes


def _ema_result(df, period):
    """(last close, EMA, date, chart history). df has a Close column (Open/High/Low/Volume optional).

    EMA is None with fewer than `period` trading days (new listing).
    """
    if isinstance(df, pd.Series):
        df = df.to_frame("Close")
    df = df[df["Close"].notna()]
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = _drop_unfinished_day(df)
    if df.empty:
        return None
    df, _ = adjust_corporate_actions(df)
    if df.empty:
        return None
    close = df["Close"].astype(float)
    last = (round(float(close.iloc[-1]), 2), pd.Timestamp(close.index[-1]).strftime("%d %b %Y"))
    hist = _payload(df)
    if len(close) < period:
        return (last[0], None, last[1], hist)
    ema = close.ewm(span=period, adjust=True).mean()
    return (last[0], round(float(ema.iloc[-1]), 2), last[1], hist)


def _drop_bad_start(df_new, df_old):
    """Yahoo sometimes gives an NSE history with wrong placeholder prices before the stock really started trading on
    NSE (30 Dec 2026, Tanfac: a flat 14.45 for weeks, then the real ~3,500). On days both exchanges have a price, the
    NSE close should be within a few % of the BSE close: NSE days before the first day that agrees (within 10%) are
    dropped when they disagree by more than 30%, so the BSE history is used for them instead."""
    common = df_old.index.intersection(df_new.index)
    if not len(common):
        return df_new
    r = (df_new.loc[common, "Close"].astype(float) / df_old.loc[common, "Close"].astype(float)).replace([float("inf")], float("nan"))
    good = r[(r > 0.9) & (r < 1.1)]
    if good.empty:
        return df_new
    start = good.index[0]
    bad = r[(r.index < start) & ((r < 0.7) | (r > 1 / 0.7))]
    if bad.empty:
        return df_new
    return df_new[df_new.index >= start]


def join_older(df_new, df_old):
    """Put the older part of a second price history (e.g. BSE, before the stock moved to NSE) in front of df_new.
    The older prices are scaled so both join smoothly on the first common day."""
    if df_old is None or df_old.empty or df_new is None or df_new.empty:
        return df_new
    df_new = _drop_bad_start(df_new, df_old)
    first = df_new.index[0]
    older = df_old[df_old.index < first]
    if len(older) < 20:
        return df_new
    common = df_old.index.intersection(df_new.index)
    f = 1.0
    if len(common):
        a, b = float(df_new.loc[common[0], "Close"]), float(df_old.loc[common[0], "Close"])
        if a > 0 and b > 0:
            f = a / b
    older = older.copy()
    for col in ("Open", "High", "Low", "Close"):
        if col in older:
            older[col] = older[col] * f
    return pd.concat([older[[c for c in df_new.columns if c in older]], df_new])


def _bad_jumps(hist):
    """Number of 60%+ one-day close jumps left in a chart history (price-data errors, e.g. placeholder prices)."""
    c = [v for v in (hist or {}).get("c") or [] if v]
    return sum(1 for a, b in zip(c, c[1:]) if not 1 / 1.6 < b / a < 1.6)


def bse_day_frame(code, folders=("bse_days", "rs_days")):
    """A stock's daily candles from the BSE daily price files the robot keeps (data/bse_days, data/rs_days),
    split / bonus gaps adjusted. DataFrame (Open/High/Low/Close/Volume) or None."""
    import csv
    import glob
    import os
    import storage
    import universe
    rows = {}
    for fo in folders:
        for f in glob.glob(os.path.join(storage.DATA, fo, "????-??-??.csv")):
            with open(f, newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    if r.get("code") == str(code):
                        try:
                            rows[os.path.basename(f)[:10]] = [float(r["open"]), float(r["high"]), float(r["low"]),
                                                              float(r["close"]), float(r["volume"] or 0)]
                        except (KeyError, ValueError):
                            pass
                        break
    if len(rows) < 20:
        return None
    ds = sorted(rows)
    rr = [rows[d] for d in ds]
    universe._raw_adjust(rr)
    return pd.DataFrame(rr, columns=["Open", "High", "Low", "Close", "Volume"], index=pd.to_datetime(ds))


def fix_with_bse(res, code, period=200):
    """Price result (close, ema, date, history) checked against the BSE daily files (30 Dec 2026, Tanfac): when the
    history still has a 60%+ one-day jump, or the BSE files go back 20+ trading days further, the BSE candles are
    used for the days the Yahoo history is missing or wrong. Returns the (maybe) better result."""
    hist = res[3] if res and len(res) > 3 else None
    if not code or not hist or not hist.get("t"):
        return res
    b = bse_day_frame(code)
    if b is None:
        return res
    first = pd.Timestamp(hist["t"][0])
    if not _bad_jumps(hist) and (b.index < first).sum() < 20:
        return res
    df = pd.DataFrame({"Close": hist["c"]}, index=pd.to_datetime(hist["t"]))
    for k, col in (("o", "Open"), ("h", "High"), ("l", "Low"), ("v", "Volume")):
        if hist.get(k) and len(hist[k]) == len(hist["t"]):
            df[col] = hist[k]
    if _bad_jumps(hist):            # keep the Yahoo days only from the first day it agrees with BSE
        df = _drop_bad_start(df, b)
        if _bad_jumps(_payload(df)):
            df = b                  # still wrong: BSE candles only
    new = _ema_result(join_older(df, b) if df is not b else b, period)
    return new or res


def close_and_ema(tickers, period=200, older=None, span="max"):
    """Yahoo Finance, whole history. Returns {ticker: (close, ema, date, history) or None}.
    older: {nse_ticker: bse_ticker} - the BSE history is joined in front when it goes back further
    (stocks that moved from BSE to NSE, or SME stocks that moved to the main board)."""
    out = {t: None for t in tickers}
    if not tickers:
        return out
    extra = sorted({b for t, b in (older or {}).items() if t in tickers and b not in tickers})
    data = yf.download(sorted(set(tickers) | set(extra)), period=span, interval="1d", auto_adjust=False,
                       group_by="ticker", progress=False, threads=True)
    cols = ("Open", "High", "Low", "Close", "Volume")

    def frame(t):
        df = data[t] if isinstance(data.columns, pd.MultiIndex) else data
        df = df[[c for c in cols if c in df]]
        return df[df["Close"].notna()] if "Close" in df else None

    for t in tickers:
        try:
            df = frame(t)
            if df is None or df.empty:
                continue
            b = (older or {}).get(t)
            if b:
                try:
                    df = join_older(df, frame(b))
                except (KeyError, TypeError):
                    pass
            out[t] = _ema_result(df, period)
        except (KeyError, TypeError):
            continue
    return out


def parse_screener_chart(payload):
    """Screener chart JSON -> (DataFrame with Close and Volume, is_weekly) or (None, False)."""
    price, vol, weekly = None, {}, False
    for ds in (payload or {}).get("datasets", []):
        metric = str(ds.get("metric", "")).lower()
        if metric == "price":
            weekly = bool((ds.get("meta") or {}).get("is_weekly"))
            dates, vals = [], []
            for point in ds.get("values", []):
                try:
                    dates.append(pd.Timestamp(point[0]))
                    vals.append(float(point[1]))
                except (TypeError, ValueError, IndexError):
                    continue
            if vals:
                price = pd.Series(vals, index=dates)
        elif metric == "volume":
            for point in ds.get("values", []):
                try:
                    vol[pd.Timestamp(point[0])] = float(point[1])
                except (TypeError, ValueError, IndexError):
                    continue
    if price is None:
        return None, False
    df = price.to_frame("Close").sort_index()
    if vol:
        df["Volume"] = pd.Series(vol).reindex(df.index)
    return df, weekly


def screener_close_and_ema(company_id, period=200, session=None, pause=1.5):
    """Price from Screener.in's chart for one company. Returns (close, ema or None, date, history) or None."""
    if not company_id:
        return None
    s = session or requests.Session()
    for days in SCREENER_DAYS:
        if storage.screener_blocked():
            return None
        try:
            r = s.get(SCREENER_CHART.format(cid=company_id, days=days), headers=HEADERS, timeout=30)
            time.sleep(pause)
            storage.screener_answer(r.status_code)
            if r.status_code == 429:
                time.sleep(15)
                continue
            if r.status_code != 200:
                print(f"Screener chart {company_id} ({days}d): HTTP {r.status_code}")
                continue
            series, weekly = parse_screener_chart(r.json())
        except (requests.RequestException, ValueError) as e:
            print(f"Screener chart {company_id} ({days}d): {e}")
            continue
        if series is None:
            continue
        if weekly:
            continue  # ask again for a shorter period, which comes back daily
        return _ema_result(series, period)
    return None
