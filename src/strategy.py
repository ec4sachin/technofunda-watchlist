"""Trading strategies (paper trading until a broker is connected).

Settings (which strategies exist, ON/OFF, paper capital and % per trade) live in data/strategies.json and are changed
from the dashboard (through the Price Alerts robot). Trades live in data/strategy_trades.json and are
written only by the daily robot, so the two robots never edit the same file.

Swing Strategy rules (given by the user) - "version 5", chosen 4 Nov 2026 after comparing backtests:
  Entry (all must be true; checked on the candles before the entry day)
    1. Daily EMA 10 > EMA 20 > EMA 50 > EMA 200
    2. The last 5 daily candles (BASE_CANDLES; 4 until 5 Nov 2026) are in a tight range: highest high - lowest low
       <= 6% of the current price, OR (rule 2b, 25 Nov 2026) highest open/close - lowest open/close <= 5% of the
       current price - either one is enough. Resistance = highest high of those candles. Buy when price goes 0.5% above it (a buy-stop order).
       Buy-stop level: 1% above the resistance for SP / DT strategies, 0.5% for the Growth-list strategy
       (a strategy can also have its own "trigger_pct" in data/strategies.json).
       Gap-up rule: if the day OPENS above the buy-stop level, buy at the open only when the open is not more than the
       gap limit above the resistance; a bigger gap = no buy that day. Gap limit per strategy (24 Nov 2026, see gap_of()):
       5% for the SP / DT strategies (24 Nov 2026; was 3% from 18 Nov 2026), 3% for the Growth-list strategy.
    3. The last candle's high is not more than 10% above EMA 10.
    4. (18 Nov 2026, switched OFF 19 Nov 2026 after the backtest - EMA50_MAX = None) The buy price is less than 15% above
       the daily EMA 50.
    (The old 42-candle "room to resistance" rule is switched off: ROOM_RULE = False.)
  Stop loss (whole quantity): 1% below the lowest low of the base, but never more than 6% below
    the actual buy price (the higher of the two is used).
  Time stop: if after 10 trading days the 50% target is not reached and the close is below +3%,
    sell everything at the close (frees the money for the next setup).
  Target: sell 50% at +20%.
  Trailing (remaining 50%): when a daily candle closes below EMA 10, its low becomes the exit line;
    if price later breaks below that low, sell the rest. A close back above EMA 10 clears the line.
"""
import math
import re

import pandas as pd

import storage

TYPES = {"swing": "Swing Strategy rules", "positional": "Positional Trading rules",
         "switch": "Smart Switch (Smallcap 100 decides the exits)",
         "weekly": "Weekly Investment rules (weekly candles)", "none": "Rules not added yet"}
TRADING_TYPES = ("swing", "positional", "switch", "weekly")
LISTS = ("SP", "DT", "BOTH", "GROWTH", "RS")   # GROWTH = your own stock list in data/universe/; RS = the RS scanner list (28 Dec 2026)
DEFAULT = [{"id": "swing", "name": "Swing Strategy", "type": "swing", "list": "SP", "capital": 1000000, "pct": 13, "rank": "low_risk",
            "on": False, "note": "EMA stack + tight 5-candle base breakout", "added": ""},
           {"id": "positional", "name": "Positional Trading", "type": "positional", "list": "SP", "capital": 1000000, "pct": 12, "rank": "low_risk",
            "on": False, "note": "Same entry · 50% at +30% · rest exits on 2 closes below EMA 50 · time stop: 40 days under +5%", "added": ""},
           {"id": "switch", "name": "Smart Switch", "type": "switch", "list": "SP", "capital": 1000000, "pct": 12, "rank": "low_risk",
            "on": False, "note": "Same entry · exits follow Smallcap 100 daily: above EMA 50 → Positional, below → Swing", "added": ""},
           {"id": "growth_switch", "name": "Smart Switch · Growth list", "type": "switch", "list": "GROWTH", "capital": 1000000, "pct": 8,
            "rank": "low_risk", "min_turnover": 5000000, "min_price": 20,
            "on": False, "note": "Smart Switch on your growth stock list (data/universe) · 8% per trade · only liquid stocks", "added": ""}]
MAX_CATCHUP_DAYS = 10
BASE_CANDLES = 5           # rule 2: number of candles in the tight base (5 chosen 5 Nov 2026 after backtest; was 4)
BASE_RANGE = 0.06          # ... and the most their range may be (share of the current price)
BASE_MEASURE = "hl"        # "hl" = highest high / lowest low (wicks count), "close" = closing prices only
BASE_BODY_RANGE = None     # rule 2b (25 Nov 2026, switched OFF same day after the backtest: Smart Switch 1501% -> 378%; 0.05 = on): the base is ALSO tight when the candle bodies (highest open/close -
                           # lowest open/close) span <= 5% of the current price. Either 2 or 2b is enough. None = off.
ROOM_RULE = False          # rule 4 / 6 (room to the 42-candle resistance) - off in version 5
TRIGGER_ABOVE = None       # buy-stop above the resistance: None = each strategy's own level (19 Nov 2026), see trigger_of()
TRIGGER_SP, TRIGGER_GROWTH = 0.01, 0.005   # 1% for SP / DT strategies, 0.5% for the Growth-list strategy (put back 24 Nov 2026 after the backtest)
PAUSE_DD = 0.15            # safety rule (24 Nov 2026): no NEW buys once a strategy's money falls 15% below its highest point;
                           # open trades keep their exits. Buying starts again when the Smallcap 100 closes above its EMA 50
                           # (the highest point then starts again from the money at that moment). None = off.
ADD_ON = True              # Add 1 (19 Nov 2026): one add-on per trade on a new breakout while the first trade is in profit
MAX_GAP = "list"           # gap limit: "list" = each strategy's own (gap_of()); a number or None (no limit) = the same for all (backtest variants)
GAP_SP, GAP_GROWTH = 0.05, 0.03   # an open more than this above the resistance = no buy that day (24 Nov 2026: SP strategies 5%, Growth list 3%)
EMA50_MAX = None           # 0.15 = buy price must be less than 15% above the daily EMA 50 (added 18 Nov 2026,
                           # switched OFF 19 Nov 2026: worse in every backtest)
MARKET_FILTER = False      # feedback loop (12 Dec 2026): True = no new buys while the Smallcap 100 is below its EMA 50
STOP_BELOW_BASE = 0.01     # stop 1% below the base low
MAX_RISK = 0.06            # ... but never more than 6% below the buy price
STOP_MODE = "base"         # "base" = 1% below the base low, capped at MAX_RISK; "fixed" = always MAX_RISK below the buy price (test of 24 Nov 2026)
GAP_COMEBACK = False       # True = an open above the 3% limit still buys if the price comes back down to the 3% level that day (test of 24 Nov 2026)
TIME_STOP_DAYS, TIME_STOP_GAIN = 10, 0.03
# Old-high exits (asked 3 Dec 2026, BACKTEST ONLY until Sacheen decides – live stays OFF):
# when the buy is NOT at an all-time high (a higher price in the last OLD_HIGH_DAYS candles is above the buy price):
#  A. the 50% target is 1% under that old high when it is closer than the normal +20% / +30% (but at least +2%)
#  B. 2 closes above the old high = treated as an all-time high again: normal target / exits
#  C. after booking at the old high, the rest is sold on 2 closes below EMA 20 (failed at the old high)
# The stop-loss does not change. At an all-time high all exits stay as they are.
OLD_HIGH_EXIT = False
OLD_HIGH_DAYS = 756        # about 3 years of daily candles (less when the stock has less history)
TARGET, BOOK_FRACTION = 0.20, 0.5
# Exit rules of each strategy type (entry rules are the same for both)
RULES = {
    # climax: after the 50% booking, sell the rest when price runs far above its EMA (rule added 5 Nov 2026).
    # (ema, level when Smallcap 100 is above its EMA 50, level when below / unknown) - "middle path" chosen 5 Nov 2026
    "swing": {"target": 0.20, "trail": "ema10_low", "time_stop": (TIME_STOP_DAYS, TIME_STOP_GAIN), "climax": ("e10", 1.24, 1.20)},
    # Positional Trading (given 4 Nov 2026): 50% at +30%; the rest exits after 2 daily closes below EMA 50 in a row;
    # before the target the stop is 1% below the base low (and never more than 6% below the buy price)
    # ema50_after_gain: e.g. 0.20 = once +20% above the buy price, 2 closes below EMA 50 exit 100% before the target
    # (tested 6 Nov 2026, not used - kept OFF on request)
    # ema50_before_target / ema50_closes_before: e.g. True / 5 = until the +30% target, 5 closes below EMA 50 sell 100%
    # (tested 6 Nov 2026: original rule had the best results, so OFF). ema50_closes = closes below EMA 50 after booking
    # time_stop (40, 0.05): Sacheen 17 Dec 2026 - before the +30% target, sell all when the trade is 40 trading days old
    # and still under +5% (study data/timestop_study_*.json). Positional Trading only - NOT Smart Switch (see manage).
    "positional": {"target": 0.30, "trail": "ema50_2close", "time_stop": (40, 0.05), "climax": ("e50", 1.48, 1.40), "ema50_after_gain": None,
                   "ema50_before_target": False, "ema50_closes": 2},
    # Weekly Investment (Sacheen, 8 Dec 2026), on finished WEEKLY candles: 30% booked at +30%; the rest is sold when the
    # price goes 1% below the low of a week that closed below the weekly EMA 10 (a standing order); climax:
    # 100% of what is left is sold when the price reaches 1.45× the weekly EMA 10 (any time, also before the target;
    # Sacheen 8 Dec 2026). Before the target otherwise only the stop loss.
    "weekly": {"target": 0.30, "book": 0.30, "trail": "ema10_low", "trail_below": 0.01, "time_stop": None,
               "climax": None}   # climax 1.45× EMA 10 removed 8 Dec 2026 PM (study: it sold the big winners too early),
}
# Weekly Investment entry (8 Dec 2026): weekly EMA 10 > 20 > 40; base = the last 2 weekly candles, high-low range within 10%
# of the price; buy-stop 1% above the higher of their opens / closes (candle bodies); no buy when the week opens more than
# 3% above that level; stop 1% below the base low, at most 10% below the buy price.
W_EMA10_MAX = 0.15   # buy price at most 15% away from last finished week's EMA 10 (Sacheen 8 Dec 2026: the stricter
                     # version, chosen after trying the live EMA 10 of the running week: +54% vs +47% in the 2-year backtest)


def live_e10(df, i, price):
    """Weekly EMA 10 of the running week if the week's price is `price` (i = last finished week)."""
    a = 2 / 11
    return float(df.e10[i]) + a * (price - float(df.e10[i]))


def near_e10(df, i, price):
    """Weekly Investment entry rule: the price is not more than 15% away from last finished week's EMA 10."""
    e = float(df.e10[i])
    return abs(price - e) <= W_EMA10_MAX * e
W_BASE_CANDLES, W_BASE_RANGE, W_TRIGGER, W_GAP, W_MAX_RISK = 3, 0.10, 0.01, 0.03, 0.10   # 3-week base from 8 Dec 2026 PM (was 2)
# test switches for the Weekly Investment study (8 Dec 2026) - live values keep today's rules
W_TRIGGER_ON = "body"    # "body" = higher of opens / closes, "high" = highest high of the base
W_MARKET = False         # True = no new buys while the Smallcap 100 is below its EMA 50
W_SKIP_WIDE = False      # True = no buy when 1% below the base low is more than W_MAX_RISK away (instead of a tighter stop)
W_STACK = "10>20>40"     # weekly EMA order needed: "10>20>40", "10>20", "10>20>40>e50" (also above the EMA 50)   # max stop 10% (8% until 8 Dec 2026 PM)
COST_PER_SIDE = 0.002      # brokerage + taxes + slippage, about 0.2% on each buy and each sell
# When several stocks give a buy signal on the same day and there is not enough free money for all,
# which one is taken first:
RANKS = {
    "alpha": "A to Z (stock name order)",
    "tight": "Tightest base first",
    "strength": "Strongest 6-month rise first",
    "near_high": "Closest to its 52-week high first",
    "trend": "Furthest above EMA 50 first",
    "low_risk": "Smallest stop-loss distance first",
    "volume": "Volume rising most first",
}
# Sunrise sector score of each SP / DT stock (filled by main.py each run, 1 Dec 2026): when several buy signals come
# on the same day, the stock with the higher sector score is taken first; the rank above decides only between equal
# scores. Stocks without a score (growth list only) come after the scored ones.
SUNRISE = {}
# Overall Rank Score (0-100, src/overall.py) of each SP / DT stock (2 Dec 2026): decides FIRST which buy signal is taken
# when several come on the same day; the sunrise score breaks a tie, then the old rank. Growth-list stocks have none.
OVERALL = {}
RANK = "low_risk"      # chosen 5 Nov 2026 (most consistent of the 7 in the stock-list backtest)
DEF_CAPITAL, DEF_PCT = 1_000_000.0, 10.0   # paper capital, and % of the CURRENT capital per trade


# ------------------------------------------------------------------ settings
def load_settings():
    data = storage.load_json("strategies.json", None)
    if not isinstance(data, dict) or not isinstance(data.get("strategies"), list):
        data = {"strategies": [dict(s) for s in DEFAULT]}
    # a built-in strategy that is new (e.g. Positional Trading) appears automatically, unless it was removed
    ids, gone = {x.get("id") for x in data["strategies"]}, set(data.get("deleted", []))
    for d in DEFAULT:
        if d["id"] not in ids and d["id"] not in gone:
            data["strategies"].append(dict(d))
    return data


def _clean(s, old=None):
    """Only safe, known fields from the dashboard."""
    old = old or {}
    out = dict(old)
    sid = str(s.get("id") or old.get("id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,30}", sid):
        return None
    out["id"] = sid
    name = str(s.get("name", old.get("name", ""))).strip()[:40]
    if not name:
        return None
    out["name"] = name
    out["type"] = s.get("type", old.get("type", "none")) if s.get("type", old.get("type", "none")) in TYPES else "none"
    out["list"] = s.get("list", old.get("list", "SP")) if s.get("list", old.get("list", "SP")) in LISTS else "SP"
    out["note"] = str(s.get("note", old.get("note", "")))[:120]
    try:
        cap = float(s.get("capital", old.get("capital", DEF_CAPITAL)))
    except (TypeError, ValueError):
        cap = DEF_CAPITAL
    try:
        pct = float(s.get("pct", old.get("pct", DEF_PCT)))
    except (TypeError, ValueError):
        pct = DEF_PCT
    if not math.isfinite(cap):
        cap = float(old.get("capital", DEF_CAPITAL))   # "nan" / "inf" are not numbers
    if not math.isfinite(pct):
        pct = float(old.get("pct", DEF_PCT))
    out["capital"] = min(max(cap, 10_000.0), 1_000_000_000.0)
    out["pct"] = min(max(pct, 1.0), 100.0)
    out.pop("amount", None)
    rk = s.get("rank", old.get("rank"))
    if rk in RANKS:
        out["rank"] = rk
    if s.get("tf") in ("daily", "weekly"):
        out["tf"] = s["tf"]
    out["on"] = bool(s.get("on", old.get("on", False)))
    out["added"] = str(old.get("added") or s.get("added") or "")[:10]
    return out


def apply_request(data, req, today=""):
    """{"action": "strategy_save", "strategy": {...}} or {"action": "strategy_delete", "id": "..."}.
    Returns True when the settings changed."""
    action = str(req.get("action", ""))
    items = data.setdefault("strategies", [])
    if action == "strategy_save" and isinstance(req.get("strategy"), dict):
        s = req["strategy"]
        old = next((x for x in items if x.get("id") == s.get("id")), None)
        new = _clean(s, old)
        if not new:
            return False
        if not new["added"]:
            new["added"] = today
        if old:
            if new["on"] and not old.get("on"):
                new["on_since"] = today
            items[items.index(old)] = new
        else:
            if new["on"]:
                new["on_since"] = today
            items.append(new)
        return True
    if action == "strategy_delete":
        if str(req.get("id")) in {d["id"] for d in DEFAULT}:
            data.setdefault("deleted", []).append(str(req.get("id")))  # do not bring a removed built-in back
        before = len(items)
        data["strategies"] = [x for x in items if x.get("id") != str(req.get("id"))]
        return len(data["strategies"]) != before
    return False


# ------------------------------------------------------------------ weekly candles (8 Dec 2026)
# "Weekly Investment" (Sacheen, 8 Dec 2026): the Positional Trading rules on WEEKLY candles. A strategy with
# "tf": "weekly" gets weekly candles (Mon–Fri, dated by the week's last trading day) built from the daily chart.
# Only finished weeks are used: a week is finished once its Friday has passed (so the Saturday 7 AM run reads it).
# The buy-stop, stop loss and +30% target work on the week's high / low like standing orders for the whole week;
# EMAs 10/20/50/200 and the 5-candle base are weekly; the EMA 50 exit needs 2 weekly closes below the weekly EMA 50.
# Weekly charts are short (a 4-year EMA 200 needs 200 weeks), so 60 weeks (~1.2 years) of history are enough here.
MIN_CANDLES = 200          # candles of history needed before a setup (daily: EMA 200)
WEEKLY_MIN = 40            # ... for weekly strategies (weekly EMA 40)


def is_weekly(st):
    return (st or {}).get("tf") == "weekly" or (st or {}).get("type") == "weekly"


def to_weekly(hist, today=""):
    """Daily chart {t, o, h, l, c, v} -> weekly chart of finished weeks."""
    from datetime import date, timedelta
    if not hist or not hist.get("t"):
        return None
    t, c = hist["t"], hist["c"]
    n = len(t)
    get = lambda k: hist.get(k) if hist.get(k) and len(hist.get(k)) == n else None
    o, h, l, v = get("o"), get("h"), get("l"), get("v")
    weeks, order = {}, []
    for i in range(n):
        if c[i] is None:
            continue
        d = date.fromisoformat(t[i][:10])
        k = d - timedelta(days=d.weekday())        # Monday of the week
        if k not in weeks:
            weeks[k] = []
            order.append(k)
        weeks[k].append(i)
    if order and today:   # last week not finished yet (its Friday has not passed)
        if date.fromisoformat(today[:10]) <= order[-1] + timedelta(days=4):
            order.pop()
    out = {"t": [], "o": [], "h": [], "l": [], "c": [], "v": []}
    real = h is not None and l is not None
    for k in order:
        ix = weeks[k]
        hs = [h[i] for i in ix if h[i] is not None] if h else []
        ls = [l[i] for i in ix if l[i] is not None] if l else []
        ok = real and len(hs) == len(ix) and len(ls) == len(ix)
        out["t"].append(t[ix[-1]][:10])
        out["c"].append(c[ix[-1]])
        out["o"].append((o[ix[0]] if o and o[ix[0]] is not None else c[ix[0]]) if ok else None)
        out["h"].append(max(hs) if ok else None)
        out["l"].append(min(ls) if ok else None)
        vs = [v[i] for i in ix if v[i] is not None] if v else []
        out["v"].append(sum(vs) / len(ix) if vs else None)   # average daily volume (keeps the liquidity rule in ₹ a day)
    if not real:
        out.pop("o"), out.pop("h"), out.pop("l")
    return out if out["t"] else None


def charts_for(st, charts, today=""):
    """The charts a strategy trades on: daily as they are, or weekly for "tf": "weekly"."""
    if not is_weekly(st):
        return charts
    return {s: w for s, w in ((s, to_weekly(h, today)) for s, h in charts.items()) if w}


# ------------------------------------------------------------------ per-strategy tuning (feedback loop, 12 Dec 2026)
# A strategy may carry "tune": {"g": {GLOBAL: value}, "r": {rule: value}} in data/strategies.json, written by the
# monthly feedback loop (src/feedback.py). While that strategy is traded or backtested these values replace the
# module settings (g) and its exit rules RULES[type] (r). Strategy fields like trigger_pct / gap_pct are stored directly.
TUNABLE = {"MAX_RISK", "BASE_RANGE", "EMA50_MAX", "MARKET_FILTER", "W_MAX_RISK", "W_BASE_RANGE", "W_GAP",
           "W_EMA10_MAX", "W_BASE_CANDLES", "W_MARKET"}


def apply_tune(st):
    """Set the strategy's tuned values; returns what to give restore_tune() afterwards."""
    tn = (st or {}).get("tune") or {}
    g, keep = globals(), {"g": {}, "r": None, "type": (st or {}).get("type")}
    for k, v in (tn.get("g") or {}).items():
        if k in TUNABLE:
            keep["g"][k] = g[k]
            g[k] = v
    rt = keep["type"]
    if tn.get("r") and rt in RULES:
        keep["r"] = dict(RULES[rt])
        RULES[rt] = {**RULES[rt], **{k: (tuple(v) if isinstance(v, list) else v) for k, v in tn["r"].items()}}
    return keep


def restore_tune(keep):
    if not keep:
        return
    globals().update(keep["g"])
    if keep.get("r") is not None:
        RULES[keep["type"]] = keep["r"]


def set_tf(st):
    """Module settings for the strategy's candles (call set_tf(None) afterwards)."""
    globals()["MIN_CANDLES"] = WEEKLY_MIN if is_weekly(st) else 200


# ------------------------------------------------------------------ candles
class Candles:
    """Daily candles as plain number arrays (fast for a candle-by-candle simulation)."""

    def __init__(self, idx, o, h, l, c, v=None, real=None):
        import numpy as np
        self.index = idx
        self.o, self.h, self.l, self.c = (np.asarray(x, dtype=float) for x in (o, h, l, c))
        self.v = np.asarray([np.nan if x is None else x for x in v], dtype=float) if v is not None else np.full(len(idx), np.nan)
        self.real = np.asarray(real, dtype=bool) if real is not None else np.ones(len(idx), dtype=bool)
        cs = pd.Series(self.c)
        for p in (10, 20, 40, 50, 200):
            setattr(self, f"e{p}", cs.ewm(span=p, adjust=True).mean().to_numpy())

    def __len__(self):
        return len(self.index)


def _frame(hist):
    """Chart history -> Candles. Missing open/high/low (approximate candles) use the close."""
    if not hist or not hist.get("t"):
        return None
    t, c = hist["t"], hist["c"]
    n = len(t)
    get = lambda k: hist.get(k) or [None] * n
    o, h, l = get("o"), get("h"), get("l")
    keep = [i for i in range(n) if c[i] is not None]
    if not keep:
        return None
    pick = lambda arr: [arr[i] if arr[i] is not None else c[i] for i in keep]
    v = hist.get("v")
    vol = [v[i] for i in keep] if v and len(v) == n else None
    # a candle is "real" when open/high/low are known; a chart with no open/high/low at all (old style) counts as real
    has = hist.get("h") is not None
    real = [(h[i] is not None and l[i] is not None) for i in keep] if has else None
    return Candles([t[i] for i in keep], pick(o), pick(h), pick(l), [c[i] for i in keep], vol, real)


def trigger_of(st):
    """Buy-stop distance above the resistance for this strategy (a fraction, e.g. 0.01 = 1%)."""
    if TRIGGER_ABOVE is not None:          # a backtest variant fixes it for all strategies
        return TRIGGER_ABOVE
    if (st or {}).get("trigger_pct") not in (None, ""):
        return float(st["trigger_pct"]) / 100
    return TRIGGER_GROWTH if (st or {}).get("list") == "GROWTH" else TRIGGER_SP


def gap_of(st):
    """Gap limit above the resistance for this strategy (a fraction; None = no limit)."""
    if MAX_GAP != "list":                  # a backtest variant fixes it for all strategies
        return MAX_GAP
    if (st or {}).get("gap_pct") not in (None, ""):
        return float(st["gap_pct"]) / 100
    return GAP_GROWTH if (st or {}).get("list") == "GROWTH" else GAP_SP


def swing_setup(df, i, above=None, gap="list"):
    """Setup using candles up to row i (the last base candle). Returns the buy-stop plan or None.
    above = buy-stop distance above the resistance (default: 1%, or the backtest variant's level)."""
    if above is None:
        above = TRIGGER_ABOVE if TRIGGER_ABOVE is not None else TRIGGER_SP
    if gap == "list":
        gap = gap_of(None)
    if i < MIN_CANDLES or i - 46 < 0:  # EMA 200 + 42 + base candles of history needed (weekly: MIN_CANDLES = 60)
        return None
    if not (df.e10[i] > df.e20[i] > df.e50[i] > df.e200[i]):                  # rule 1
        return None
    n, price = BASE_CANDLES, float(df.c[i])
    if not df.real[i - n + 1:i + 2 if i + 1 < len(df) else i + 1].all():
        return None   # base (or the buy day) is only an approximate candle (close only): no trade
    if BASE_MEASURE == "close":
        res, low = float(df.c[i - n + 1:i + 1].max()), float(df.c[i - n + 1:i + 1].min())
    else:
        res, low = float(df.h[i - n + 1:i + 1].max()), float(df.l[i - n + 1:i + 1].min())
    body_hi = float(max(df.o[i - n + 1:i + 1].max(), df.c[i - n + 1:i + 1].max()))
    body_lo = float(min(df.o[i - n + 1:i + 1].min(), df.c[i - n + 1:i + 1].min()))
    tight_hl = (res - low) <= BASE_RANGE * price                                 # rule 2
    tight_body = BASE_BODY_RANGE is not None and (body_hi - body_lo) <= BASE_BODY_RANGE * price   # rule 2b
    if not (tight_hl or tight_body):
        return None
    if df.h[i] > df.e10[i] * 1.10:                                           # rule 3
        return None
    entry = round(res * (1 + above), 2)
    if EMA50_MAX is not None and entry >= df.e50[i] * (1 + EMA50_MAX):         # rule 4 (18 Nov 2026)
        return None
    r42 = float(df.h[i - 41 - n:i - n + 1].max())                                    # rule 4
    room = (r42 - entry) / price * 100
    if ROOM_RULE and r42 > entry and 1 < room < 15:   # rule 4 + rule 6 (switched off in version 5)
        return None
    stop = stop_of(low, entry)
    score = _scores(df, i, entry, stop, (res - low) / price * 100)
    return {"score": score, "trigger": entry, "above_pct": round(above * 100, 2), "max_gap": gap, "max_open": round(res * (1 + gap), 2) if gap is not None else None, "stop": round(stop, 2), "base_low": round(low, 2), "resistance": round(res, 2), "r42": round(r42, 2),
            "room": round(room, 1) if r42 > entry else None, "range_pct": round((res - low) / price * 100, 1),
            "body_pct": round((body_hi - body_lo) / price * 100, 1), "tight_by": "wicks" if tight_hl else "bodies",
            "base_from": df.index[i - n + 1], "base_to": df.index[i]}


def weekly_setup(df, i, above=None, gap="list"):
    """Weekly Investment setup on weekly candles up to row i (the last base week)."""
    n = W_BASE_CANDLES
    if i < MIN_CANDLES or i - n + 1 < 0:
        return None
    if not (df.e10[i] > df.e20[i] and (W_STACK == "10>20" or df.e20[i] > df.e40[i])):   # weekly EMA 10 > 20 > 40
        return None
    if W_STACK == "10>20>40>e50" and not df.e40[i] > df.e50[i]:
        return None
    if not df.real[i - n + 1:i + 2 if i + 1 < len(df) else i + 1].all():
        return None
    price = float(df.c[i])
    hi, low = float(df.h[i - n + 1:i + 1].max()), float(df.l[i - n + 1:i + 1].min())
    if hi - low > W_BASE_RANGE * price:                                           # 3-week range within 10%
        return None
    body = float(max(df.o[i - n + 1:i + 1].max(), df.c[i - n + 1:i + 1].max())) if W_TRIGGER_ON == "body" else hi   # higher of opens / closes
    entry = round(body * (1 + W_TRIGGER), 2)
    if not near_e10(df, i, entry):                                                # more than 15% from last week's EMA 10
        return None
    stop = max(low * (1 - STOP_BELOW_BASE), entry * (1 - W_MAX_RISK))
    if W_SKIP_WIDE and low * (1 - STOP_BELOW_BASE) < entry * (1 - W_MAX_RISK):
        return None
    score = _scores(df, i, entry, stop, (hi - low) / price * 100)
    return {"score": score, "trigger": entry, "above_pct": round(W_TRIGGER * 100, 2), "max_gap": W_GAP, "max_open": round(body * (1 + W_GAP), 2),
            "stop": round(stop, 2), "base_low": round(low, 2), "resistance": round(body, 2), "r42": None, "room": None,
            "range_pct": round((hi - low) / price * 100, 1), "body_pct": None, "tight_by": f"weekly {n}-candle base",
            "base_from": df.index[i - n + 1], "base_to": df.index[i]}


def setup_of(st, df, i):
    """The strategy's setup on candle i (Weekly Investment has its own rules)."""
    if (st or {}).get("type") == "weekly":
        return weekly_setup(df, i)
    return swing_setup(df, i, above=trigger_of(st), gap=gap_of(st))


def _scores(df, i, entry, stop, range_pct):
    """Numbers for choosing between setups (all known before the buy day)."""
    import numpy as np
    c = float(df.c[i])
    hi52 = float(df.h[max(0, i - 249):i + 1].max())
    def avg(x):
        x = x[~np.isnan(x)]
        return float(x.mean()) if len(x) else None
    v20, v100 = avg(df.v[max(0, i - 19):i + 1]), avg(df.v[max(0, i - 99):i + 1])
    r = lambda x: None if x is None or x != x else round(float(x), 2)
    return {"tight": r(range_pct),
            "strength": r((c / float(df.c[i - 126]) - 1) * 100) if i >= 126 else None,
            "near_high": r((1 - c / hi52) * 100),
            "trend": r((c / float(df.e50[i]) - 1) * 100),
            "low_risk": r((entry - stop) / entry * 100),
            "volume": r(v20 / v100) if v20 is not None and v100 else None}


def rank_value(x, how=None):
    """Sort value of a setup or trade for the chosen rank (smaller = taken first)."""
    how = how or RANK
    sc = (x.get("plan") or x).get("score") or {}
    v = sc.get(how)
    if how == "alpha" or how not in RANKS:
        return 0.0
    if v is None:
        return 1e9          # unknown: last
    return -v if how in ("strength", "trend", "volume") else v


# ------------------------------------------------------------------ trades
def _days(a, b):
    from datetime import date
    try:
        return (date.fromisoformat(b) - date.fromisoformat(a)).days
    except ValueError:
        return None


def _sell(t, day, qty, price, reason):
    qty = min(qty, t["remaining"])
    if qty <= 0:
        return None
    t["remaining"] -= qty
    charges = round(COST_PER_SIDE * qty * (t["entry"] + price), 2)
    pnl = round(qty * (price - t["entry"]) - charges, 2)
    t["exits"].append({"date": day, "qty": qty, "price": round(price, 2), "reason": reason, "pnl": pnl, "charges": charges})
    t["pnl"] = round(sum(x["pnl"] for x in t["exits"]), 2)
    if t["remaining"] == 0:
        t["status"] = "closed"
        t["closed_on"] = day
        t["pnl_pct"] = round(t["pnl"] / (t["entry"] * t["qty"]) * 100, 2)
        t["hold_days"] = _days(t["entry_date"], day)
    return {"symbol": t["symbol"], "name": t["name"], "qty": qty, "price": round(price, 2), "reason": reason,
            "pnl": pnl, "strategy": t["strategy"], "date": day, "trade": t["id"], "closed": t["status"] == "closed",
            "trade_pnl": t["pnl"], "entry": t["entry"], "entry_date": t["entry_date"]}


SWITCH_MODE = "daily"   # chosen 4 Nov 2026 (best in both backtest years). Smart Switch: "entry" = rules fixed on the buy day, "up" = upgrade to Positional
                        # when small caps turn strong, "daily" = follow the index every day


def target_for(t, ttype=None):
    """Target price of a trade: entry + the rule's %, or 1% under the old high when that is closer (rule A)."""
    normal = round(t["entry"] * (1 + RULES[ttype or t.get("type", "swing")]["target"]), 2)
    oh = t.get("old_high")
    if OLD_HIGH_EXIT and oh and oh * 0.99 < normal:
        t["oh_target"] = True
        return round(max(oh * 0.99, t["entry"] * 1.02), 2)
    t["oh_target"] = False
    return normal


def _old_high_rules(t, df, j):
    """Rules B and C for a trade bought below an old high. Returns a sell (rule C) or None."""
    oh = t.get("old_high")
    if not (OLD_HIGH_EXIT and oh):
        return None
    c = float(df.c[j])
    t["above_oh"] = t.get("above_oh", 0) + 1 if c > oh else 0
    if t["above_oh"] >= 2:                                   # B: broke out above the old high – normal rules again
        t["old_high"], t["oh_broken"] = None, df.index[j]
        if not t["booked"]:
            t["target"] = target_for(t)
        return None
    if t["booked"] and t.get("oh_booked") and t["remaining"]:   # C: booked at the old high and turning down
        t["below20"] = t.get("below20", 0) + 1 if c < float(df.e20[j]) else 0
        if t["below20"] >= 2:
            return _sell(t, df.index[j], t["remaining"], c, "Failed at the old high (2 closes below EMA 20)")
    return None


def _apply_switch(t, df, j, mood):
    """Smart Switch during the trade: change the exit rules when the Nifty Smallcap 100 crosses its EMA 50."""
    if not t.get("switch") or mood is None or j < 1 or SWITCH_MODE == "entry":
        return
    m = mood.on(df.index[j - 1])   # the index as known before this day's trading
    if m is None:
        return
    want = "positional" if m[0] else "swing"
    if SWITCH_MODE == "up" and (want != "positional" or t["type"] == "positional" or t["booked"]):
        return
    if want != t["type"]:
        t["type"] = want
        # exit memory of the other mode is not carried over (EMA 10 signal candle, closes below EMA 50)
        t["below50"], t["signal_low"], t["signal_date"] = 0, None, None
        if not t["booked"]:
            t["target"] = target_for(t, want)
        t.setdefault("switches", []).append(f"{df.index[j]}: → {want}")


def manage(t, df, j, mood=None):
    """Apply the exit rules to an open trade on candle j. Returns the sells made."""
    _apply_switch(t, df, j, mood)
    day = df.index[j]
    o, h, l, c, e10 = float(df.o[j]), float(df.h[j]), float(df.l[j]), float(df.c[j]), float(df.e10[j])
    rules = RULES.get(t.get("type", "swing"), RULES["swing"])
    book_f = rules.get("book", BOOK_FRACTION)
    tgt_txt = f"Target +{rules['target'] * 100:g}% ({book_f * 100:g}% booked)"
    done = []
    t["days"] = t.get("days", 0) + 1
    t["peak"] = round(max(float(t.get("peak") or 0), h), 2)   # highest price since the buy
    if LEAVE_EXIT is not None and not t.get("booked") and LEAVE_EXIT(t["symbol"], day):   # RS study: left the RS list
        s = _sell(t, day, t["remaining"], c, "Left the RS list")
        return [s] if s else []
    # stop loss (whole remaining quantity). Gap down: sold at the open.
    if l <= t["stop"]:
        s = _sell(t, day, t["remaining"], min(o, t["stop"]), t.get("stop_reason", "Stop loss"))
        return [s] if s else []
    # 50% at +20%
    booked_today = False
    if not t["booked"] and h >= t["target"]:
        booked_today = True
        half = int(t["qty"] * book_f) or t["qty"]
        s = _sell(t, day, half, max(o, t["target"]), "Old high target (50% booked 1% under the old high)" if t.get("oh_target") else tgt_txt)
        t["booked"] = True
        t["oh_booked"] = bool(t.get("oh_target") and t.get("old_high"))
        if s:
            done.append(s)
        if t["status"] == "closed":
            return done
    # old-high rules B and C (only when OLD_HIGH_EXIT is on and the buy was below an old high)
    s = _old_high_rules(t, df, j)
    if s:
        return done + [s]
    # time stop: not moving -> free the money (Swing: 10 days +3%; Positional Trading: 40 days +5%, 17 Dec 2026)
    ts = rules["time_stop"]
    if t.get("switch") and t["type"] == "positional":
        ts = None   # Smart Switch keeps no time stop in its positional mode (study 17 Dec 2026: no gain)
    if ts and not t["booked"] and t["days"] >= ts[0] and c < t["entry"] * (1 + ts[1]):
        s = _sell(t, day, t["remaining"], c, f"Time stop ({ts[0]} days, under +{ts[1] * 100:g}%)")
        return done + ([s] if s else [])
    # climax exit for the rest: price far above its EMA (level from the day before = a waiting sell order)
    cx = rules.get("climax")
    if cx and (t["booked"] or rules.get("climax_any")) and t["remaining"] and j > 0:
        ema_name, strong, weak = cx
        m = mood.on(df.index[j - 1]) if mood else None
        mult = strong if (m and m[0]) else weak
        level = float(getattr(df, ema_name)[j - 1]) * mult
        if h >= level:
            # on the booking day the climax order only starts after the target fill: never below the target
            px = max(o, level, t["target"]) if booked_today else max(o, level)
            s = _sell(t, day, t["remaining"], px,
                      f"Climax exit ({mult:g}× EMA {ema_name[1:]} = ₹{level:,.2f})")
            if s:
                done.append(s)
            return done
    # Positional: the rest exits at the close of the 2nd daily close below EMA 50 in a row
    if rules["trail"] == "ema50_2close":
        gain = rules.get("ema50_after_gain")
        gained = bool(gain) and float(t.get("peak") or 0) >= t["entry"] * (1 + gain)
        if t["booked"] or gained or rules.get("ema50_before_target"):
            t["below50"] = t.get("below50", 0) + 1 if c < float(df.e50[j]) else 0
            need = rules.get("ema50_closes", 2) if t["booked"] else rules.get("ema50_closes_before", rules.get("ema50_closes", 2))
            if t["below50"] >= need:
                s = _sell(t, day, t["remaining"], c, f"Trailing EMA 50 exit ({rules.get('ema50_closes', 2)} closes below)" if t["booked"]
                          else f"EMA 50 exit after +{gain * 100:g}% gain ({need} closes below)" if gained
                          else f"EMA 50 exit before target ({need} closes below)")
                if s:
                    done.append(s)
        return done
    # Swing: trailing EMA 10 for the rest (study variant trail_always: also before the target)
    if t["booked"] or rules.get("trail_always"):
        if t.get("signal_low") is not None and t.get("signal_date") != day and l < t["signal_low"]:
            s = _sell(t, day, t["remaining"], min(o, t["signal_low"]),
                      "Trailing weekly EMA 10 exit (1% below the low of the week that closed below it)" if rules.get("trail_below") else "Trailing EMA 10 exit")
            if s:
                done.append(s)
            return done
        te = float(getattr(df, rules.get("trail_ema", "e10"))[j])
        if rules.get("trail_close") and c < te:    # study variant: sell at the close below the EMA
            s = _sell(t, day, t["remaining"], c, f"Close below weekly EMA {rules.get('trail_ema', 'e10')[1:]}")
            if s:
                done.append(s)
            return done
        if c < te:
            t["signal_low"], t["signal_date"] = round(l * (1 - rules.get("trail_below", 0)), 2), day
        elif c > te:
            t["signal_low"], t["signal_date"] = None, None
    return done


def capital_of(st, book):
    """Paper capital now = starting capital + all profits/losses so far; free cash = capital - money in open trades."""
    sid = st.get("id")
    start = float(st.get("capital", DEF_CAPITAL))
    done = (book.get("realized") or {}).get(sid)
    if done is None:  # older trade files: add up the closed trades once
        done = sum(t["pnl"] for t in book.get("closed", []) if t["strategy"] == sid)
    part = sum(t["pnl"] for t in book.get("open", []) if t["strategy"] == sid)
    invested = sum(t["entry"] * t["remaining"] for t in book.get("open", []) if t["strategy"] == sid)
    equity = start + done + part
    return {"start": start, "equity": round(equity, 2), "invested": round(invested, 2), "cash": round(equity - invested, 2),
            "pct": float(st.get("pct", DEF_PCT))}


def equity_now(st, book):
    """Money of the strategy at today's prices: capital + closed profits + open trades at their last price."""
    cap = capital_of(st, book)
    mtm = sum((float(t.get("ltp") or t["entry"]) - t["entry"]) * t["remaining"] for t in book.get("open", [])
              if t["strategy"] == st.get("id"))
    return round(cap["equity"] + mtm, 2)


def update_guard(st, book, mood, today=""):
    """Safety rule: track the highest money point; pause new buys after a PAUSE_DD fall, resume when the
    Smallcap 100 is back above its EMA 50. Returns "paused", "resumed" or None (no change)."""
    if PAUSE_DD is None:
        return None
    g = book.setdefault("guard", {}).setdefault(st.get("id"), {})
    eq = equity_now(st, book)
    if not g.get("paused"):
        g["peak"] = max(float(g.get("peak") or 0), eq, float(st.get("capital", DEF_CAPITAL)) if not g.get("peak") else 0)
        g["equity"], g["fall_pct"] = eq, round((1 - eq / g["peak"]) * 100, 1) if g["peak"] else 0.0
        if eq <= g["peak"] * (1 - PAUSE_DD):
            g.update(paused=True, since=today)
            return "paused"
        return None
    g["equity"], g["fall_pct"] = eq, round((1 - eq / g["peak"]) * 100, 1) if g.get("peak") else 0.0
    m = mood.now() if mood else None
    if m and m[0]:
        g.update(paused=False, peak=eq, resumed=today, fall_pct=0.0)
        g.pop("since", None)
        return "resumed"
    return None


def paused(st, book):
    return PAUSE_DD is not None and bool(((book.get("guard") or {}).get(st.get("id")) or {}).get("paused"))


SIZE_FN = None   # backtests: market-based size of the strategy being tested (set by size_fn_of, 14 Dec 2026)
SIZE_RULES = {"fall_10pct": "Smallcap 100 10%+ below its 1-year high", "below_ema50": "Smallcap 100 below its EMA 50"}


def size_mult(st, mood, day):
    """Market-based position size (Sacheen 14 Dec 2026, deep size study): st["size_rule"] = {"weak": rule, "mult": m}
    -> new trades get m × the normal size while the market is weak by that rule (0 = no new buys)."""
    r = (st or {}).get("size_rule") or {}
    if not r or mood is None or not hasattr(mood, "weak"):
        return 1.0
    w = mood.weak(r.get("weak"), day)
    return float(r.get("mult", 1)) if w else 1.0


def size_fn_of(st, mood):
    return (lambda d: size_mult(st, mood, d)) if (st or {}).get("size_rule") and mood is not None else None


def trade_size(st, cap, mood=None, day=""):
    """Money for one new trade: pct% of the current capital (needs that much free cash), × the market-based size."""
    size = cap["equity"] * cap["pct"] / 100 * size_mult(st, mood, day)
    return size if cap["cash"] >= size * 0.999 and size > 0 else 0.0


def exit_type(st, day, mood):
    """Which exit rules a new trade gets. Smart Switch: Smallcap 100 above its EMA 50 -> positional, else swing."""
    if st.get("type") != "switch":
        return st.get("type", "swing"), ""
    m = mood.on(day) if mood else None
    if m is None:
        return "swing", "Smallcap 100 unknown → Swing exits"
    return ("positional", f"Smallcap 100 {m[1]:,.0f} above EMA 50 {m[2]:,.0f} → Positional exits") if m[0] else \
           ("swing", f"Smallcap 100 {m[1]:,.0f} below EMA 50 {m[2]:,.0f} → Swing exits")


LIQ_DAYS = 20   # liquidity: average traded value (close x volume) over the last 20 daily candles


def liquid(st, df, i):
    """Liquidity filter of the strategy (min_turnover in ₹ a day, min_price in ₹), on candles up to i.
    A stock without volume data does not pass when a turnover minimum is set."""
    import numpy as np
    mp, mt = float(st.get("min_price") or 0), float(st.get("min_turnover") or 0)
    if mp and float(df.c[i]) < mp:
        return False
    if mt:
        a = max(0, i - LIQ_DAYS + 1)
        val = df.c[a:i + 1] * df.v[a:i + 1]
        val = val[~np.isnan(val)]
        if len(val) < LIQ_DAYS // 2 or float(val.mean()) < mt:
            return False
    return True


def turnover(df, i):
    import numpy as np
    a = max(0, i - LIQ_DAYS + 1)
    val = df.c[a:i + 1] * df.v[a:i + 1]
    val = val[~np.isnan(val)]
    return round(float(val.mean())) if len(val) else None


def add_ok(base, df, j, day):
    """Add 1 (live from 19 Nov 2026): may this open first trade get its one add-on on candle j?
    Only once per trade, only while it is in profit (the candle before closed above the first buy price)."""
    if not ADD_ON or base.get("add_done") or base.get("status") != "open":
        return False
    if day is not None and base["entry_date"] >= day:
        return False
    return j >= 1 and float(df.c[j - 1]) > base["entry"]


def stop_of(base_low, entry):
    """Stop-loss for a buy at entry: 1% below the base low but at most MAX_RISK below the buy price,
    or (STOP_MODE "fixed") always MAX_RISK below the buy price."""
    if STOP_MODE == "fixed":
        return entry * (1 - MAX_RISK)
    return max(base_low * (1 - STOP_BELOW_BASE), entry * (1 - MAX_RISK))


def stop_reason(stop, base_low):
    if STOP_MODE != "fixed" and stop == round(base_low * (1 - STOP_BELOW_BASE), 2):
        return f"Stop loss (1% below {BASE_CANDLES}-candle base)"
    return f"Stop loss ({MAX_RISK * 100:g}% {'below buy price' if STOP_MODE == 'fixed' else 'max risk'})"


def gap_too_big(plan, df, j):
    """True when candle j opens more than MAX_GAP (3%) above the resistance and (GAP_COMEBACK) never comes back
    down to that level during the day: no buy. MAX_GAP None = no limit."""
    g = _plan_gap(plan)
    if g is None:
        return False
    o = df.o[j]
    cap = plan["resistance"] * (1 + g)
    if not (o is not None and o == o and float(o) > cap):
        return False
    return not (GAP_COMEBACK and float(df.l[j]) <= cap)


def _plan_gap(plan):
    return plan["max_gap"] if "max_gap" in plan else gap_of(None)


def fill_price(plan, df, j):
    """Buy price on candle j (the buy-stop was hit): the buy-stop, or the open on a gap up within the limit,
    or the 3% level when the day opened above it and came back down (GAP_COMEBACK)."""
    o = float(df.o[j])
    g = _plan_gap(plan)
    if g is not None and o > plan["resistance"] * (1 + g):
        return round(plan["resistance"] * (1 + g), 2)
    return max(plan["trigger"], o)


# Entry-rule comparison (18 Nov 2026): the old rule (1% above, any gap) vs the new rule (0.5% above, no buy on a gap > 3%)
# (buy-stop above resistance, max gap, max distance above EMA 50)
# "new" = the live rule (each strategy's own buy-stop level: None = not fixed), 19 Nov 2026
# 24 Nov 2026: "new" = live (SP strategies 1% / 5% gap, Growth list 0.5% / 3%); "gap3" = 3% for all (the rule of 18-24 Nov);
# "old" = 1% buy-stop and no gap limit. (The "comeback" test of 24 Nov 2026 was not used: GAP_COMEBACK stays False.)
ENTRY_VARIANTS = {"old": {"TRIGGER_ABOVE": 0.01, "MAX_GAP": None}, "new": {}, "gap3": {"MAX_GAP": 0.03}}


def backtest_variant(variant, *args, **kw):
    """backtest() with another entry rule for a moment (the module settings are put back afterwards)."""
    return backtest_with(ENTRY_VARIANTS[variant], *args, **kw)


def backtest_with(overrides, *args, **kw):
    """backtest() with some module settings changed for a moment, e.g. {"TRIGGER_ABOVE": 0.005, "COST_PER_SIDE": 0.004}."""
    g = globals()
    keep = {k: g[k] for k in overrides}
    g.update(overrides)
    try:
        return backtest(*args, **kw)
    finally:
        g.update(keep)


# Study hooks (28 Dec 2026, RS Smart Switch backtest): ALLOW(sym, date) -> may a trade start from that day's setup;
# LEAVE_EXIT(sym, date) -> sell the whole trade at the close (stock left the RS list). None = not used (live trading).
ALLOW = None
LEAVE_EXIT = None


def try_entry(st, sym, name, df, j, mode="paper", money=None, mood=None):
    """Entry on candle j if the setup on the candle before is triggered. Returns (trade, sells on the same day) or (None, [])."""
    if ALLOW is not None and not ALLOW(sym, df.index[j - 1]):   # RS study (28 Dec 2026): only stocks in the list that day
        return None, []
    plan = setup_of(st, df, j - 1)
    if plan and not liquid(st, df, j - 1):
        return None, []
    if not plan or df.h[j] < plan["trigger"]:
        return None, []
    if gap_too_big(plan, df, j):   # opened more than the gap limit above the resistance: risk not favourable, no buy
        return None, []
    sid = st.get("id")
    entry = fill_price(plan, df, j)  # buy-stop, the open on a gap up, or the 3% level when it came back
    if EMA50_MAX is not None and entry >= df.e50[j - 1] * (1 + EMA50_MAX):   # gap open 15%+ above EMA 50: no buy
        return None, []
    if (MARKET_FILTER or (st.get("type") == "weekly" and W_MARKET)) and mood is not None:
        m = mood.on(df.index[j - 1])
        if m is not None and not m[0]:
            return None, []
    if st.get("type") == "weekly" and not near_e10(df, j - 1, entry):   # at the buy: more than 15% from last week's EMA 10
        return None, []
    money = float(money if money is not None else st.get("capital", DEF_CAPITAL) * st.get("pct", DEF_PCT) / 100)
    ttype, regime = exit_type(st, df.index[j - 1], mood)
    qty = math.floor(money / entry)
    if qty < 1:
        return None, []
    if st.get("type") == "weekly":   # 1% below the base low, at most 10% below the buy price
        stop = round(max(plan["base_low"] * (1 - STOP_BELOW_BASE), entry * (1 - W_MAX_RISK)), 2)
        why = "Stop loss (1% below the 3-week base low)" if stop > entry * (1 - W_MAX_RISK) + 0.005 else "Stop loss (10% below the buy price)"
    else:
        stop = round(stop_of(plan["base_low"], entry), 2)
        why = stop_reason(stop, plan["base_low"])
    t = {"id": f"{sid}-{sym}-{df.index[j]}", "strategy": sid, "strategy_name": st.get("name", sid),
         "symbol": sym, "name": name, "entry_date": df.index[j], "entry": round(entry, 2),
         "type": ttype, "regime": regime, "switch": st.get("type") == "switch",
         "qty": qty, "remaining": qty, "stop": stop, "stop_reason": why, "days": 0,
         "target": round(entry * (1 + RULES[ttype]["target"]), 2),
         "booked": False, "signal_low": None, "signal_date": None, "exits": [], "pnl": 0.0,
         "status": "open", "mode": mode, "money": round(money, 2), "peak": round(float(df.h[j]), 2), "plan": {k: plan.get(k) for k in ("resistance", "range_pct", "r42", "room", "score", "above_pct")}}
    if OLD_HIGH_EXIT and j > 0:   # bought below an old high? (highest high of the last ~3 years before today)
        oh = float(df.h[max(0, j - OLD_HIGH_DAYS):j].max())
        if oh > t["entry"] * 1.005:
            t["old_high"] = round(oh, 2)
            t["target"] = target_for(t)
    sells = []
    if df.l[j] <= t["stop"]:  # fell back to the stop on the same day
        s = _sell(t, df.index[j], t["remaining"], t["stop"], why + " — same day")
        if s:
            sells.append(s)
    return t, sells


def _log_buy(t):
    return {"date": t["entry_date"], "strategy": t["strategy_name"], "mode": t["mode"], "action": "BUY", "symbol": t["symbol"],
            "name": t["name"], "qty": t["qty"], "price": t["entry"], "value": round(t["qty"] * t["entry"], 2),
            "reason": ("Add-on (half size) · " if t.get("add") else "")
                      + f"Breakout above ₹{t['plan']['resistance']:g} + {t['plan'].get('above_pct') or 1:g}% (stop ₹{t['stop']:g}, target ₹{t['target']:g})"
                      + (f" · {t['regime']}" if t.get("regime") else ""),
            "pnl": "", "pnl_pct": "", "hold_days": "", "trade_id": t["id"]}


def _log_sell(s, t):
    return {"date": s["date"], "strategy": t["strategy_name"], "mode": t["mode"], "action": "SELL", "symbol": s["symbol"],
            "name": s["name"], "qty": s["qty"], "price": s["price"], "value": round(s["qty"] * s["price"], 2),
            "reason": s["reason"], "pnl": s["pnl"], "pnl_pct": round((s["price"] - t["entry"]) / t["entry"] * 100, 2),
            "hold_days": _days(t["entry_date"], s["date"]), "trade_id": t["id"]}


def run(settings, book, charts, sp, dt, today="", mood=None, growth=None, rs=None):
    """Process new daily candles for every ON strategy. Changes `book` (trades file) in place.
    Returns events for the Telegram message and the dashboard; events["log"] = rows for the trade log.
    growth: {symbol: name} of your own stock list (strategies with list "GROWTH"); None when not loaded today."""
    book.setdefault("open", [])
    book.setdefault("closed", [])
    book.setdefault("last_day", {})
    book["setups"] = {}
    events = {"entries": [], "exits": [], "setups": {}, "log": [],
              "names": {x.get("id"): x.get("name") for x in settings.get("strategies", [])}}
    frames = {s: _frame(h) for s, h in charts.items()}
    frames = {s: f for s, f in frames.items() if f is not None}
    daily_frames, weekly_frames, tune_keep = frames, None, None
    growth = growth or {}
    rs = rs or {}    # {code: {"name", "p12", "p52"}} of the RS scanner list
    names = {s: (sp.get(s) or dt.get(s) or {}).get("name") or growth.get(s) or (rs.get(s) or {}).get("name") or s for s in frames}
    growth_loaded = growth is not None
    for st in settings.get("strategies", []):
        sid = st.get("id")
        if st.get("type") not in TRADING_TYPES:
            continue
        lst = st.get("list", "SP")
        if is_weekly(st):          # Weekly Investment (8 Dec 2026): finished weekly candles
            if weekly_frames is None:
                wk = charts_for(st, charts, today)
                weekly_frames = {s: f for s, f in ((s, _frame(h)) for s, h in wk.items()) if f is not None}
            frames = weekly_frames
        else:
            frames = daily_frames
        set_tf(st)
        restore_tune(tune_keep)
        tune_keep = apply_tune(st)   # feedback-loop settings of this strategy (12 Dec 2026)
        mine = {t["symbol"]: t for t in book["open"] if t["strategy"] == sid and not t.get("add")}   # first trades
        adds = {t["symbol"]: t for t in book["open"] if t["strategy"] == sid and t.get("add")}      # Add 1 trades
        on = bool(st.get("on"))
        if not on and not mine and not adds:
            continue  # OFF and nothing open. (OFF with open trades: they are still managed until they close)
        scan = (set(sp) if lst == "SP" else set(dt) if lst == "DT" else set(growth) if lst == "GROWTH"
                else {c for c, x in rs.items() if (x.get("p12") or 0) >= float(st.get("min_p12", 0))
                      and (x.get("p52") or 0) >= float(st.get("min_p52", 0))} if lst == "RS" else set(sp) | set(dt))
        stop_buys = paused(st, book)   # safety rule: no new buys (open trades are still managed)
        if lst == "RS" and st.get("min_rs_count") and len(rs) < float(st["min_rs_count"]):
            stop_buys = True   # market breadth (28 Dec 2026): too few smallcap leaders in the RS list = weak market, no new buys
        if not on:
            scan = set()
        seen = book["last_day"].get(sid)
        if not isinstance(seen, dict):
            seen = book["last_day"][sid] = {}

        def close(t):
            real = book.setdefault("realized", {})
            if sid not in real:
                real[sid] = sum(x["pnl"] for x in book["closed"] if x["strategy"] == sid)
            real[sid] = round(real[sid] + t["pnl"], 2)
            # exact counts per strategy (the closed list itself is shortened)
            stats = book.setdefault("stats", {})
            if sid not in stats:
                old = [x for x in book["closed"] if x["strategy"] == sid]
                stats[sid] = {"closed": len(old), "wins": sum(1 for x in old if x["pnl"] > 0)}
            stats[sid]["closed"] += 1
            stats[sid]["wins"] += t["pnl"] > 0
            book["open"].remove(t)
            book["closed"].append(t)
            (adds if t.get("add") else mine).pop(t["symbol"], None)

        # new candles of each stock since its last checked one. A stock seen for the first time (strategy just
        # switched ON, or newly added to the list) starts from its next new candle. Open trades get every missed
        # candle (so no stop loss is missed); other stocks at most the last MAX_CATCHUP_DAYS.
        todo = {}
        for sym, df in frames.items():
            if sym not in scan and sym not in mine and sym not in adds:
                continue
            since = seen.get(sym) or df.index[-1]
            seen[sym] = max(since, df.index[-1])   # never backwards (a chart one day short must not repeat a day)
            js = [k for k, d in enumerate(df.index) if d > since]
            if sym not in mine and sym not in adds:
                js = js[-MAX_CATCHUP_DAYS:]
            if js:
                todo[sym] = {df.index[k]: k for k in js}
        # day by day (all stocks), exits first, then the buy signals in rank order - like real trading
        for day in sorted({d for x in todo.values() for d in x}):
            exited = set()
            for sym in sorted(todo):
                j = todo[sym].get(day)
                for t in [x for x in (mine.get(sym), adds.get(sym)) if x]:
                    if j is None or t["entry_date"] >= day:
                        continue
                    df = frames[sym]
                    before = t["type"]
                    sells = manage(t, df, j, mood)
                    if t["type"] != before:
                        events.setdefault("switched", []).append({"symbol": sym, "name": t["name"], "strategy": sid, "to": t["type"],
                                                                  "target": None if t["booked"] else t["target"], "date": day})
                    for s_ in sells:
                        events["exits"].append(s_)
                        events["log"].append(_log_sell(s_, t))
                    if t["status"] == "closed":
                        close(t)
                        exited.add(sym)
            signals = []
            for sym in sorted(todo):
                j = todo[sym].get(day)
                if j is None or j < 1 or sym in exited or sym not in scan or sym in adds or stop_buys:
                    continue
                df = frames[sym]
                base = mine.get(sym)
                if base is not None and not add_ok(base, df, j, day):
                    continue   # already held, and no Add 1 possible
                plan = setup_of(st, df, j - 1)
                if plan and df.h[j] >= plan["trigger"] and liquid(st, df, j - 1):
                    if gap_too_big(plan, df, j):
                        events.setdefault("gap_skips", []).append({"symbol": sym, "name": names.get(sym, sym), "date": day, "strategy": sid,
                                                                   "open": round(float(df.o[j]), 2), "max_open": plan["max_open"],
                                                                   "gap_pct": round(plan["max_gap"] * 100, 1)})
                        continue
                    signals.append((-OVERALL.get(sym, -1), -SUNRISE.get(sym, -1), rank_value(plan, st.get("rank")), sym, j))
            for _, _, _, sym, j in sorted(signals):
                df = frames[sym]
                base = mine.get(sym)
                cap = capital_of(st, book)
                if base is not None:      # Add 1: half of the first buy's money, needs that much free cash
                    money = float(base.get("money") or base["entry"] * base["qty"]) * ADD_FRACTION
                    money = money if cap["cash"] >= money * 0.999 else 0.0
                else:
                    money = trade_size(st, cap, mood, day)
                if not money:
                    events.setdefault("skipped", []).append({"symbol": sym, "name": names.get(sym, sym), "date": day, "strategy": sid,
                                                             "add": base is not None})
                    continue  # no free capital (all money in open trades)
                t, sells = try_entry(st, sym, names.get(sym, sym), df, j, money=money, mood=mood)
                if not t:
                    continue
                if base is not None:
                    if t["entry"] <= base["entry"]:
                        continue          # an add-on only above the first buy price
                    t["add"], t["base_id"] = 1, base["id"]
                    t["id"] += "-add1"
                    base["add_done"] = True
                    adds[sym] = t
                else:
                    mine[sym] = t
                book["open"].append(t)
                events["entries"].append({"symbol": sym, "name": t["name"], "qty": t["qty"], "price": t["entry"], "add": bool(t.get("add")),
                                          "stop": t["stop"], "target": t["target"], "strategy": sid, "regime": t.get("regime", "")})
                events["log"].append(_log_buy(t))
                for s_ in sells:
                    events["exits"].append(s_)
                    events["log"].append(_log_sell(s_, t))
                if t["status"] == "closed":
                    close(t)
        if lst != "GROWTH" or growth_loaded:   # (growth prices missing today: keep its stocks' last checked days)
            for sym in [x for x in seen if (x not in frames or x not in scan) and x not in mine and x not in adds]:
                seen.pop(sym)  # stock left the lists
        for t in list(mine.values()) + list(adds.values()):  # last price of open trades (also stocks not in SP / DT)
            df = daily_frames.get(t["symbol"])   # (weekly strategies too: today's price)
            if df is not None:
                t["ltp"], t["ltp_date"] = round(float(df.c[-1]), 2), df.index[-1]
        # setups for the next session: a buy-stop to place today
        ready = []
        for sym in sorted(scan if on and not stop_buys else ()):
            df = frames.get(sym)
            base = mine.get(sym)
            if df is None or sym in adds or (base is not None and not add_ok(base, df, len(df), None)):
                continue
            plan = setup_of(st, df, len(df) - 1)
            if plan and liquid(st, df, len(df) - 1) and (base is None or plan["trigger"] > base["entry"]):
                cap = capital_of(st, book)
                money = (float(base.get("money") or base["entry"] * base["qty"]) * ADD_FRACTION) if base else cap["equity"] * cap["pct"] / 100
                qty = max(1, math.floor(money / plan["trigger"]))
                ready.append({"symbol": sym, "name": names.get(sym, sym), "add": base is not None, "buy_above": plan["trigger"], "max_open": plan["max_open"], "gap_pct": round(plan["max_gap"] * 100, 1) if plan["max_gap"] is not None else None, "stop": plan["stop"],
                              "qty": qty, "amount": round(qty * plan["trigger"], 2), "range_pct": plan["range_pct"],
                              "risk_pct": round((plan["trigger"] - plan["stop"]) / plan["trigger"] * 100, 1),
                              "as_of": df.index[-1], "score": plan["score"], "turnover": turnover(df, len(df) - 1), "_r": rank_value(plan, st.get("rank")),
                              "sunrise": SUNRISE.get(sym), "overall": OVERALL.get(sym)})
        ready.sort(key=lambda x: (-(x["overall"] if x["overall"] is not None else -1),
                                  -(x["sunrise"] if x["sunrise"] is not None else -1), x.pop("_r"), x["symbol"]))
        book["setups"][sid] = ready
        events["setups"][sid] = ready
        if st.get("type") == "switch":
            m = mood.now() if mood else None
            book.setdefault("mood", {})[sid] = events.setdefault("mood", {})[sid] = (
                {"above": m[0], "close": m[1], "ema50": m[2], "date": m[3], "rules": "Positional" if m[0] else "Swing"} if m else None)
        book.setdefault("capital", {})[sid] = capital_of(st, book)
        events.setdefault("capital", {})[sid] = book["capital"][sid]
        ch = update_guard(st, book, mood, today or max((f.index[-1] for f in frames.values()), default=""))
        if ch:
            g = book["guard"][sid]
            events.setdefault("guard", []).append({"strategy": sid, "change": ch, "equity": g["equity"], "peak": g["peak"]})
        events.setdefault("guard_now", {})[sid] = dict(book.get("guard", {}).get(sid) or {})
    set_tf(None)
    restore_tune(tune_keep)
    frames = daily_frames
    # keep the last 300 closed trades of each strategy (one busy strategy must not push out the others)
    keep, n = [], {}
    for t in reversed(book["closed"]):
        n[t["strategy"]] = n.get(t["strategy"], 0) + 1
        if n[t["strategy"]] <= 300:
            keep.append(t)
    book["closed"] = keep[::-1]
    return events


# ------------------------------------------------------------------ backtest
def backtest(st, charts, names, symbols, money=100000.0, mood=None):
    """The same rules on all past candles of `symbols` (one first trade per stock at a time, plus Add 1 when ADD_ON).
    Note: these are stocks in the list TODAY, so the result is more optimistic than real life."""
    return backtest_pyramid(st, charts, names, symbols, money=money, mood=mood, max_adds=1 if ADD_ON else 0)


def backtest_single(st, charts, names, symbols, money=100000.0, mood=None):
    """The old backtest: one trade per stock at a time, no add-on."""
    trades = []
    for sym in symbols:
        df = _frame(charts.get(sym))
        if df is None or len(df) < MIN_CANDLES + 48:
            continue
        t = None
        for j in range(MIN_CANDLES + 47, len(df)):
            if t:
                manage(t, df, j, mood)
                if t["status"] == "closed":
                    trades.append(t)
                    t = None
                continue
            t, _ = try_entry(st, sym, names.get(sym, sym), df, j, mode="backtest", money=money, mood=mood)
            if t and t["status"] == "closed":
                trades.append(t)
                t = None
        if t:
            last = float(df.c[-1])
            t["ltp"] = last
            t["last_date"] = df.index[-1]
            t["open_pnl"] = round((last - t["entry"]) * t["remaining"] - COST_PER_SIDE * t["remaining"] * (t["entry"] + last), 2)
            trades.append(t)
    return trades


def _mark_open(t, df):
    last = float(df.c[-1])
    t["ltp"] = last
    t["last_date"] = df.index[-1]
    t["open_pnl"] = round((last - t["entry"]) * t["remaining"] - COST_PER_SIDE * t["remaining"] * (t["entry"] + last), 2)


ADD_FRACTION = 0.5    # pyramiding test: the add-on gets half of the first buy's money (19 Nov 2026)


def backtest_pyramid(st, charts, names, symbols, money=100000.0, mood=None, max_adds=1):
    """Add 1 (backtested 19 Nov 2026, live from 19 Nov 2026 - ADD_ON): like backtest_single(), but while a stock is held a NEW
    setup breakout adds ONE more position (half of the first buy's money) when the first trade is in profit:
    the day before the breakout closed above the first buy price, and the new buy price is above it too.
    The add-on is its own trade (own stop / target / exits by the same rules). One add-on per first trade.
    Add-on trades carry "add": 1 and "base_id" (the first trade); portfolio() gives them half of that trade's money
    and skips them when the first trade itself was not taken."""
    trades = []
    for sym in symbols:
        df = _frame(charts.get(sym))
        if df is None or len(df) < MIN_CANDLES + 48:
            continue
        held, base, adds = [], None, 0
        for j in range(MIN_CANDLES + 47, len(df)):
            closed_today = False
            for t in list(held):
                manage(t, df, j, mood)
                if t["status"] == "closed":
                    trades.append(t)
                    held.remove(t)
                    closed_today = True
            if base is not None and base["status"] == "closed":
                base = None      # first trade over: add-ons left keep running on their own rules, but no new adds
            if closed_today:
                continue
            if not held:
                t, _ = try_entry(st, sym, names.get(sym, sym), df, j, mode="backtest", money=money, mood=mood)
                if t:
                    base, adds = t, 0
                    if t["status"] == "closed":
                        trades.append(t)
                        base = None
                    else:
                        held.append(t)
                continue
            if base is None or adds >= max_adds or float(df.c[j - 1]) <= base["entry"]:
                continue
            t, _ = try_entry(st, sym, names.get(sym, sym), df, j, mode="backtest", money=money * ADD_FRACTION, mood=mood)
            if not t or t["entry"] <= base["entry"]:
                continue
            adds += 1
            t["add"] = adds
            t["base_id"] = base["id"]
            t["id"] += f"-add{adds}"
            if t["status"] == "closed":
                trades.append(t)
            else:
                held.append(t)
        for t in held:
            _mark_open(t, df)
            trades.append(t)
    return trades


def pyramid_summary(trades, start, end="9999", capital=DEF_CAPITAL, pct=DEF_PCT, rank=None):
    """Portfolio result of a pyramid backtest + how the add-on trades alone did."""
    p = portfolio(trades, start, end, capital=capital, pct=pct, rank=rank)
    ad = [t for t in trades if t.get("add") and start <= t["entry_date"] < end]
    done = [t for t in ad if t["status"] == "closed"]
    rets = [t["pnl"] / (t["entry"] * t["qty"]) * 100 for t in done if t["qty"]]
    return {"return_pct": p["return_pct"], "trades": p["trades"], "win_rate": p["win_rate"], "max_drawdown_pct": p["max_drawdown_pct"],
            "skipped": p["skipped"], "addons": len(ad), "addon_closed": len(done),
            "addon_win_rate": round(sum(1 for t in done if t["pnl"] > 0) / len(done) * 100, 1) if done else None,
            "addon_avg_return_pct": round(sum(rets) / len(rets), 2) if rets else None}


def portfolio(trades, start, end="9999", capital=DEF_CAPITAL, pct=DEF_PCT, rank=None, pause_dd=None, mood=None, size_by_market=None,
              size_fn=None):
    """The backtest trades taken in date order with one money pot: each trade gets pct% of the capital at that
    moment (profits grow the size), a trade is skipped when there is not enough free cash.
    Trade results already include costs.
    pause_dd (e.g. 0.15) = the safety rule: no new trades once the money (closed results, open trades at cost) is that far
    below its highest point, until the Smallcap 100 (mood) is above its EMA 50 again."""
    # open trades count at today's price (their booked part + the rest at the last close)
    todo = sorted([t for t in trades if start <= t["entry_date"] < end and (t["status"] == "closed" or "open_pnl" in t)],
                  key=lambda t: (t["entry_date"], rank_value(t, rank), t["symbol"]))
    cash, opn, taken, skipped, wins, months, rows = float(capital), [], 0, 0, 0, {}, []

    def settle(upto):
        """Money comes back on each sell day (the 50% booking frees its part at once, as in paper trading)."""
        nonlocal cash, opn, wins
        keep = []
        for x in opn:
            while x["parts"] and x["parts"][0][0] <= upto:
                d, frac, ret = x["parts"].pop(0)
                back, gain = x["money"] * frac, x["money"] * ret
                cash += back + gain
                x["out"] -= back
                x["gain"] += gain
                months[d[:7]] = round(months.get(d[:7], 0) + gain, 2)
            if x["parts"]:
                keep.append(x)
                continue
            wins += x["gain"] > 0
            rows.append({"name": x["name"], "symbol": x["symbol"], "entry_date": x["d"], "closed_on": x["end"], "open": x["open"],
                         "money": round(x["money"]), "pnl": round(x["gain"], 2), "pnl_pct": round(x["gain"] / x["money"] * 100, 2)})
        opn = keep

    sizes = {}   # money given to each trade taken (add-on trades of the pyramiding test get a share of their first trade's)
    top, halted, pauses = float(capital), False, 0
    for t in todo:
        settle(t["entry_date"])
        equity = cash + sum(x["out"] for x in opn)
        if pause_dd is not None:
            if halted:
                m = mood.on(t["entry_date"]) if mood else None
                if m and m[0]:
                    halted, top = False, equity
            else:
                top = max(top, equity)
                if equity <= top * (1 - pause_dd):
                    halted, pauses = True, pauses + 1
            if halted:
                continue
        size = equity * pct / 100
        sf = size_fn if size_fn is not None else SIZE_FN
        if sf is not None:                        # market-based size: a multiplier for the entry day
            size *= sf(t["entry_date"])
            if size <= 0:
                continue
        if size_by_market and mood is not None:   # market-based size test (14 Dec 2026): (strong, weak) multipliers
            m = mood.on(t["entry_date"])
            if m is not None:
                size *= size_by_market[0] if m[0] else size_by_market[1]
            if size <= 0:
                continue
        if t.get("base_id"):
            if t["base_id"] not in sizes:
                continue          # the first trade was not taken: nothing to add to
            size = sizes[t["base_id"]] * ADD_FRACTION
        if cash < size * 0.999:
            skipped += 1
            continue
        sizes[t.get("id")] = size
        cash -= size
        still = t["status"] != "closed"
        base = t["entry"] * t["qty"]
        parts = sorted((x["date"], x["qty"] / t["qty"], x["pnl"] / base) for x in t.get("exits", []))
        if still:   # the rest at the last price
            parts.append((t.get("last_date", "9999-12"), t["remaining"] / t["qty"], t.get("open_pnl", 0) / base))
        if not parts:
            parts = [(t.get("closed_on") or "9999-12", 1.0, t["pnl"] / base)]
        opn.append({"end": parts[-1][0], "money": size, "out": size, "gain": 0.0, "parts": parts,
                    "name": t["name"], "symbol": t["symbol"], "d": t["entry_date"], "open": still})
        taken += 1
    settle("9999")
    eq, peak, dd, curve = float(capital), float(capital), 0.0, []
    for m in sorted(months):
        eq += months[m]
        peak = max(peak, eq)
        dd = max(dd, (peak - eq) / peak)
        curve.append([m, round(eq, 2)])
    first = todo[0]["entry_date"] if todo else start
    n_open = sum(1 for r in rows if r.get("open"))
    return {"start": start, "capital": capital, "pct": pct, "final": round(cash, 2), "profit": round(cash - capital, 2), "open_trades": n_open,
            "return_pct": round((cash / capital - 1) * 100, 1), "trades": taken, "skipped": skipped, "wins": wins, "pauses": pauses,
            "win_rate": round(wins / taken * 100, 1) if taken else None, "max_drawdown_pct": round(dd * 100, 1),
            "months": months, "curve": curve, "first_trade": first, "trades_list": rows[-200:][::-1]}


# ------------------------------------------------------------------ performance
def report(trades):
    """How good is the strategy? Works on closed trades (open ones are listed separately)."""
    closed = sorted([t for t in trades if t["status"] == "closed"], key=lambda t: t.get("closed_on", ""))
    opn = [t for t in trades if t["status"] != "closed"]
    wins = [t for t in closed if t["pnl"] > 0]
    loss = [t for t in closed if t["pnl"] <= 0]
    gw, gl = sum(t["pnl"] for t in wins), -sum(t["pnl"] for t in loss)
    eq, peak, dd, curve, months = 0.0, 0.0, 0.0, [], {}
    for t in closed:
        eq += t["pnl"]
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
        curve.append([t["closed_on"], round(eq, 2)])
        m = t["closed_on"][:7]
        months[m] = round(months.get(m, 0) + t["pnl"], 2)
    pct = [t.get("pnl_pct") or 0 for t in closed]
    holds = [t.get("hold_days") for t in closed if t.get("hold_days") is not None]
    n = len(closed)
    return {
        "trades": n, "open": len(opn), "wins": len(wins), "losses": len(loss),
        "win_rate": round(len(wins) / n * 100, 1) if n else None,
        "total_pnl": round(eq, 2),
        "open_pnl": round(sum(t.get("open_pnl", 0) for t in opn), 2),
        "avg_win": round(gw / len(wins), 2) if wins else None,
        "avg_loss": round(-gl / len(loss), 2) if loss else None,
        "profit_factor": round(gw / gl, 2) if gl > 0 else None,
        "expectancy": round(eq / n, 2) if n else None,
        "avg_return_pct": round(sum(pct) / n, 2) if n else None,
        "best": max((t["pnl"] for t in closed), default=None),
        "worst": min((t["pnl"] for t in closed), default=None),
        "max_drawdown": round(dd, 2),
        "avg_hold_days": round(sum(holds) / len(holds), 1) if holds else None,
        "first": closed[0]["entry_date"] if closed else None, "last": closed[-1]["closed_on"] if closed else None,
        "curve": curve, "months": months,
    }


def stats(book, sid=None):
    closed = [t for t in book.get("closed", []) if sid is None or t["strategy"] == sid]
    wins = [t for t in closed if t["pnl"] > 0]
    return {"trades": len(closed), "wins": len(wins), "win_rate": round(len(wins) / len(closed) * 100) if closed else None,
            "pnl": round(sum(t["pnl"] for t in closed), 2)}


# ------------------------------------------------------------------ market health
EDGE_TRADES, EDGE_MIN, EDGE_GOOD, EDGE_WEAK = 30, 10, 2.0, 1.0


def edge(closed, last=EDGE_TRADES, min_trades=EDGE_MIN, good=EDGE_GOOD, weak=EDGE_WEAK):
    """Smallcap market health from your own paper trades (all strategies): the latest `last` closed trades.
    Edge factor = (Win% / Loss%) x (Avg gain % / Avg loss %).  Above 2 = Healthy, below 1 = Weak, between = Neutral.
    A trade's result is its whole P&L % after costs (both halves of a trade that booked 50%)."""
    done = sorted([t for t in closed or [] if t.get("status") == "closed" and t.get("pnl_pct") is not None],
                  key=lambda t: (t.get("closed_on") or "", t.get("entry_date") or ""))[-last:]
    pct = [float(t["pnl_pct"]) for t in done]
    gains, losses = [x for x in pct if x > 0], [-x for x in pct if x <= 0]
    out = {"trades": len(pct), "wins": len(gains), "losses": len(losses), "last": last, "min": min_trades,
           "good": good, "weak": weak, "since": done[0].get("closed_on") if done else None}
    if not pct:
        return {**out, "edge": None, "status": "waiting"}
    out["win_pct"] = round(100 * len(gains) / len(pct), 1)
    out["avg_gain"] = round(sum(gains) / len(gains), 2) if gains else 0.0
    out["avg_loss"] = round(sum(losses) / len(losses), 2) if losses else 0.0
    if not gains:
        e = 0.0
    elif not losses or out["avg_loss"] == 0:
        e = None           # no losing trade yet: edge cannot be divided out, counted as healthy
    else:
        e = round((len(gains) / len(losses)) * (out["avg_gain"] / out["avg_loss"]), 2)
    out["edge"] = e
    if len(pct) < min_trades:
        out["status"] = "few"
    elif e is None or e > good:
        out["status"] = "healthy"
    elif e < weak:
        out["status"] = "weak"
    else:
        out["status"] = "neutral"
    return out


HEALTH_LABEL = {"healthy": "🟢 Healthy", "neutral": "🟡 Neutral", "weak": "🔴 Weak", "few": "⚪ Too few trades yet",
                "waiting": "⚪ No closed trades yet"}



def rules_table(settings):
    """Plain-English rules of every trading strategy, for the website's rules table (28 Dec 2026).
    Returns {"cols": [{id, name}], "rows": [{"k": label, "v": {id: text}}]} built from the live settings and rule constants."""
    sts = [s for s in (settings or {}).get("strategies", []) if s.get("type") in TRADING_TYPES]
    LN = {"SP": "SP list", "DT": "DT list", "BOTH": "SP + DT", "GROWTH": "Growth list (~960 stocks)", "RS": "RS list (smallcap leaders)"}
    rows = {}

    def put(k, sid, txt):
        rows.setdefault(k, {})[sid] = txt
    for s in sts:
        sid, typ, lst = s["id"], s.get("type"), s.get("list", "SP")
        wk = typ == "weekly"
        scan = LN.get(lst, lst)
        if lst == "RS" and (s.get("min_p12") or s.get("min_p52")):
            scan += f" · only 12-week percentile ≥ {s.get('min_p12', 0):g} and 52-week ≥ {s.get('min_p52', 0):g}"
        if s.get("min_turnover"):
            scan += f" · traded ₹{float(s['min_turnover']) / 1e7:g} cr+ a day"
        if s.get("min_price"):
            scan += f" · price ₹{float(s['min_price']):g}+"
        put("Stocks", sid, scan)
        put("Candles", sid, "Weekly (finished weeks)" if wk else "Daily")
        if wk:
            put("Trend", sid, "Weekly EMA 10 > 20 > 40")
            put("Base", sid, f"Last {W_BASE_CANDLES} weeks within {W_BASE_RANGE * 100:g}%")
            put("Not stretched", sid, f"Buy price at most {W_EMA10_MAX * 100:g}% above last week's EMA 10")
            put("Buy", sid, f"{W_TRIGGER * 100:g}% above the higher open/close of the base")
            put("Gap limit", sid, f"No buy if the week opens {W_GAP * 100:g}%+ above the buy level")
            put("Stop loss", sid, f"1% below the base low, at most {W_MAX_RISK * 100:g}% below the buy price")
        else:
            trig = trigger_of(s)   # the strategy's own buy level (trigger_pct, e.g. RS Balanced 1.5%)
            gap = GAP_GROWTH if lst == "GROWTH" else GAP_SP
            put("Trend", sid, "EMA 10 > 20 > 50 > 200")
            put("Base", sid, f"Last {BASE_CANDLES} candles within {BASE_RANGE * 100:g}% (high to low)")
            put("Not stretched", sid, "Last high at most 10% above EMA 10")
            put("Buy", sid, f"{trig * 100:g}% above the base high (buy-stop)")
            put("Gap limit", sid, f"No buy if it opens {gap * 100:g}%+ above the base high")
            put("Stop loss", sid, f"{STOP_BELOW_BASE * 100:g}% below the base low, at most {MAX_RISK * 100:g}% below the buy price")
        sr = s.get("size_rule") or {}
        mk = ("No new buys while Smallcap 100 is below EMA 50" if sr.get("weak") == "below_ema50" and not sr.get("mult")
              else f"{sr.get('mult', 1):g}× size while Smallcap 100 is 10%+ below its 1-year high" if sr.get("weak") == "fall_10pct"
              else f"{sr.get('mult', 1):g}× size while Smallcap 100 is below EMA 50" if sr.get("weak") == "below_ema50" else "None")
        if s.get("min_rs_count"):
            mk = (mk + " · " if mk != "None" else "") + f"no new buys when the RS list has fewer than {s['min_rs_count']:g} stocks"
        put("Market filter", sid, mk)
        put("Buy order (money short)", sid, RANKS.get(s.get("rank") or "", "Overall rank, then sector score") if lst in ("RS", "GROWTH")
            else "Overall rank, then sunrise sector score, then " + RANKS.get(s.get("rank") or "", "-").lower())
        put("Size", sid, f"{float(s.get('pct', DEF_PCT)):g}% of the money per trade (start ₹{float(s.get('capital', DEF_CAPITAL)) / 1e5:g} lakh)")
        put("Add-on", sid, "Add 1: half size on a new breakout while in profit" if ADD_ON else "No")
        put("Safety pause", sid, f"No new buys when money is {PAUSE_DD * 100:g}% below its high")

        def ex(rule_key):
            r = RULES[rule_key]
            book = f"{r.get('book', BOOK_FRACTION) * 100:g}% at +{r['target'] * 100:g}%"
            if r["trail"] == "ema50_2close":
                rest = f"After {r.get('ema50_closes', 2)} closes below EMA 50 in a row"
            elif rule_key == "weekly":
                rest = "1% below the low of a week that closed under weekly EMA 10"
            else:
                rest = "Below the low of a day that closed under EMA 10"
            cx = r.get("climax")
            ema = cx[0].upper().replace("E", "EMA ") if cx else ""
            clx = (f"After booking: price {(cx[1] - 1) * 100:g}% above {ema} ({(cx[2] - 1) * 100:g}% when Smallcap 100 is below EMA 50)" if cx else "None")
            clx_s = f"price {(cx[1] - 1) * 100:g}% above {ema}" if cx else "none"
            clx_w = f"price {(cx[2] - 1) * 100:g}% above {ema}" if cx else "none"
            ts = r.get("time_stop")
            return book, rest, clx, (f"Sell all if under +{ts[1] * 100:g}% after {ts[0]} days" if ts else "None"), clx_s, clx_w
        if typ == "switch":
            p, w = ex("positional"), ex("swing")
            put("Book profit", sid, f"Strong market: {p[0]} · weak market: {w[0]}")
            put("Rest of the trade", sid, f"Strong: {p[1]} · weak: {w[1]}")
            put("Climax (sell the rest)", sid, f"After booking – strong: {p[4]} · weak: {w[5]}")
            put("Time stop", sid, f"Strong: none · weak: {w[3]}")
            put("Market decides exits", sid, "Yes – Smallcap 100 above EMA 50 = positional exits, below = swing exits")
        else:
            b, r_, c_, t_, _, _ = ex(typ if typ in RULES else "swing")
            put("Book profit", sid, b)
            put("Rest of the trade", sid, r_)
            put("Climax (sell the rest)", sid, c_)
            put("Time stop", sid, t_)
            put("Market decides exits", sid, "No")
        if s.get("tune"):
            put("Feedback-loop change", sid, ", ".join(f"{k} = {v}" for k, v in s["tune"].items()))
    order = ["Stocks", "Candles", "Trend", "Base", "Not stretched", "Buy", "Gap limit", "Stop loss", "Market filter", "Size", "Add-on",
             "Safety pause", "Buy order (money short)", "Book profit", "Rest of the trade", "Climax (sell the rest)", "Time stop", "Market decides exits", "Feedback-loop change"]
    return {"cols": [{"id": s["id"], "name": s.get("name", s["id"])} for s in sts],
            "rows": [{"k": k, "v": rows[k]} for k in order if k in rows]}
