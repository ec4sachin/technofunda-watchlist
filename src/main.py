"""TechnoFunda Watchlist robot.

  python src/main.py            -> daily run (Steps 1-4), plus monthly review (Step 5) on the 1st
  python src/main.py daily      -> only Steps 1-4
  python src/main.py monthly    -> only Step 5 (full fundamental review of SP and DT)
"""
import html
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from datetime import datetime as _DT  # used for parsing dates

import yaml

sys.path.insert(0, os.path.dirname(__file__))
import emails  # noqa: E402
import fundamentals as fx  # noqa: E402
import bhav  # noqa: E402
import prices  # noqa: E402
import storage  # noqa: E402
import announce  # noqa: E402
import strategy  # noqa: E402
import robust  # noqa: E402
import market  # noqa: E402
import universe  # noqa: E402
import rs  # noqa: E402
import sectors  # noqa: E402
import telegram as tg  # noqa: E402
import web  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
IST = timezone(timedelta(hours=5, minutes=30))


def cfg(name):
    with open(os.path.join(ROOT, "config", name), encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def entry(symbol, name="", source="", today=""):
    return {"symbol": symbol, "name": name, "added_on": today, "source": source, "last_close": "",
            "ema200": "", "last_fund_check": "", "fund_result": "", "yahoo_override": "", "consolidated": "yes",
            "marks_detail": "", "screener_id": ""}


def missing_count(row):
    """How many marks checks had no data last time (n/a)."""
    try:
        return sum(1 for item in json.loads(row.get("marks_detail") or "[]") if item[3] == "n/a")
    except (ValueError, IndexError, TypeError):
        return 0


def detail_json(items):
    """Compact per-check marks for the dashboard: [[label, got, out_of, detail], ...]."""
    return json.dumps([[a, b, c, d] for a, b, c, d in items], ensure_ascii=False, separators=(",", ":"))


# ----------------------------------------------------------------- Steps 1-4
def daily(sp, dt, settings, rules_cfg, state, today, report, history, snaps, charts, mr=None, mr_charts=None):
    need = float(rules_cfg.get("new_stock_pass", 7))
    full = rules_cfg.get("full_marks", 11)

    # Step 1 - collect stocks from the 5 email alerts + the investors you follow (Mukul Agrawal, Ashish Kacholia)
    gmail, pwd = os.getenv("GMAIL_ADDRESS"), os.getenv("GMAIL_APP_PASSWORD")
    candidates, per_alert = {}, {}
    if gmail and pwd:
        try:
            candidates, new_ids, per_alert = emails.fetch_alert_stocks(
                gmail, pwd, settings["alerts"], settings.get("email_days_back", 3), set(state["seen_email_ids"]),
                investors=settings.get("investors"),
                investor_days_back=None if state.get("investors_since") else 45)   # first time: their last 45 days
            state["seen_email_ids"].extend(new_ids)
            state.setdefault("investors_since", today)
        except Exception as e:  # keep going with the rest of the run
            report["warnings"].append(f"Could not read Gmail: {e}")
    else:
        report["warnings"].append("Gmail not set up (GMAIL_ADDRESS / GMAIL_APP_PASSWORD missing)")
    report["per_alert"] = per_alert
    report["email_total"] = len(candidates)
    # what the investors did in stocks that are already in your lists (a "holds" line is not news)
    report["investor_moves"] = [(c, (sp.get(c) or dt.get(c))["name"] or s["name"], f"{'SP' if c in sp else 'DT'} · " + "; ".join(
        n for n in s.get("notes", []) if ": holds" not in n)) for c, s in candidates.items()
        if (c in sp or c in dt) and any(": holds" not in n for n in s.get("notes", []))]

    # Step 2 + 3 - check fundamentals of stocks not already in SP/DT, add passers to SP
    fresh = {c: s for c, s in candidates.items() if c not in sp and c not in dt}
    report["already_listed"] = len(candidates) - len(fresh)
    # stocks whose Screener page could not be read on an earlier run are tried again (for up to 5 days)
    pending = state.setdefault("pending", {})
    for code, s in list(pending.items()):
        if code in sp or code in dt or _days_since(s.get("since", today), today) > 5:
            pending.pop(code)
        elif code not in fresh:
            fresh[code] = s
    for code, s in fresh.items():
        m = fx.fetch_metrics(code, s.get("consolidated", True))
        if m and fx.completeness(m) < 3:
            m = None
        if not m:
            pending.setdefault(code, {**s, "since": today})
            report["unchecked"].append((code, s["name"], "Screener page could not be read — will try again tomorrow"))
            continue
        pending.pop(code, None)
        got, out_of, items = fx.score(m, rules_cfg)
        snaps[code] = fx.snapshot(m, today)
        mk = f"{fx.on_full_scale(got, out_of, rules_cfg):g}/{full:g}"
        ok = fx.passes(got, out_of, need, rules_cfg)
        if s.get("force") == "every":   # Sacheen asked to add it anyway even below pass marks (17 Dec 2026, Bluestone)
            ok = True
        slow = _slow_growth(m, rules_cfg, "new_stock_min_profit_growth")
        fa = s.get("force") in ("all", "every")   # Sacheen asked to add it anyway (14 Dec 2026): only the marks must pass
        if fa:
            slow = None
        if ok and slow:   # TTM profit growth below 20%: not added (rule of 11 Nov 2026)
            ok = False
            mk = f"{mk} · {slow}"
        low_g = _low_guidance(code, snaps[code], rules_cfg, "new_stock_min_revenue_guidance") if ok and not fa else None
        if low_g:         # management's revenue guidance below 20% (rules.yaml): not added (13 Nov 2026; 20% from 21 Nov 2026)
            ok = False
            mk = f"{mk} · {low_g}"
        no_g = _no_guidance_growth(code, m, snaps[code], rules_cfg) if ok and not fa else None
        if no_g:          # no revenue guidance: TTM profit growth must be 25%+ instead (rule of 21 Nov 2026)
            ok = False
            mk = f"{mk} · {no_g}"
        low_ct = _low_cash_tax(m, rules_cfg) if ok and not fa else None
        if low_ct:        # cash tax / tax expense (3y) not above 0.6: not added (24 Dec 2026)
            ok = False
            mk = f"{mk} · {low_ct}"
        rs_note = ""
        min_rs, min_rs3 = float(rules_cfg.get("new_stock_min_rs") or 0), float(rules_cfg.get("new_stock_min_rs3") or 0)
        if ok and not slow and s.get("force"):   # Sacheen asked to add it anyway (13 Dec 2026): marks must pass, RS rule skipped
            rs_note = ("special case: marks, growth, guidance and RS rules skipped (asked by Sacheen)" if s.get("force") == "every"
                       else "special case: growth, guidance and RS rules skipped (asked by Sacheen)" if fa
                       else "special case: RS rule skipped (asked by Sacheen)")
        elif ok and not slow and (min_rs or min_rs3):   # Relative Strength ratings (1-99): 12-month and 3-month must be above the levels
            try:
                status, _, rs_note = rs.check(code, m, min_rs, min_rs3=min_rs3)
            except Exception as e_:   # never stop the run for this
                status, rs_note = "retry", f"RS check failed: {e_}"
            if status == "retry":
                pending.setdefault(code, {**s, "since": today})
                report["unchecked"].append((code, s["name"], f"marks {mk} passed, but {rs_note} — will try again tomorrow"))
                continue
            if status == "fail":
                ok = False
        if ok:
            e = entry(code, s["name"] or m.get("_name", ""), ", ".join(s["sources"]), today)
            e.update(last_fund_check=today, fund_result=mk, marks_detail=detail_json(items),
                     consolidated="yes" if "consolidated" in m.get("_path", "") else "no",
                     screener_id=m.get("_company_id", ""))
            set_codes(e, m)
            sp[code] = e
            why = "; ".join(s.get("notes") or []) or ", ".join(s["sources"])
            if rs_note:
                e["rs"] = rs_note
            rs_txt = f" · {rs_note}" if rs_note else ""
            report["added"].append((code, e["name"], f"marks {mk}{rs_txt} · " + why))
            history.append({"date": today, "symbol": code, "name": e["name"], "action": "ADDED to SP",
                            "reason": f"marks {mk}{'; ' + rs_note if rs_note else ''}; from " + why})
        else:
            report["rejected"].append((code, s["name"], mk + (f" · {rs_note}" if rs_note else "") +
                                       (f" ({s['sources'][0]})" if s.get("notes") else "")))

    # Marks (not removal) for: stocks added by hand that were never marked, and stocks whose
    # last marks had 2+ checks without data (re-read, in case the other Screener page is complete)
    for list_name, items in (("SP", sp), ("DT", dt)):
        for sym, row in items.items():
            if row.get("last_fund_check") and missing_count(row) < 2 and sym in snaps:
                continue
            m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
            if not m:
                continue
            got, out_of, marks = fx.score(m, rules_cfg)
            snaps[sym] = fx.snapshot(m, today)
            was, was_missing = row.get("fund_result", ""), missing_count(row) >= 2 or not row.get("last_fund_check")
            row.update(last_fund_check=today, fund_result=f"{fx.on_full_scale(got, out_of, rules_cfg):g}/{full:g}",
                       marks_detail=detail_json(marks), name=row["name"] or m.get("_name", ""),
                       consolidated="yes" if "consolidated" in m.get("_path", "") else "no",
                       screener_id=m.get("_company_id", "") or row.get("screener_id", ""))
            set_codes(row, m)
            if was != row["fund_result"] or (was_missing and missing_count(row) < 2):
                note = row["fund_result"] + (f" (was {was})" if was else "")
                report["first_marked"].append((sym, row["name"], note))

    # NSE / BSE codes for stocks that do not have them yet (one time per stock)
    for items in (sp, dt):
        for sym, row in items.items():
            if row.get("nse") or row.get("bse") or row.get("codes_checked"):
                continue
            m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
            set_codes(row, m)
            if m and m.get("_company_id") and not row.get("screener_id"):
                row["screener_id"] = m["_company_id"]
            if m and not (row.get("nse") or row.get("bse")):
                row["codes_checked"] = today  # page has no exchange links: do not try every day

    # Sub-sector of each stock for the Sector Rotation tab (read once from its Screener page, 60 stocks a run)
    try:
        classify(sp, dt, snaps)
    except Exception as e:   # never stop the run for this
        report["warnings"].append(f"Sub-sector reading failed: {e}")
    # Business Overview text ("About" + "Key Points" of the Screener page): 60 stocks a run until every stock has it,
    # then refreshed weekly (7 Dec 2026: each stock read again when its text is 7+ days old)
    try:
        read_about(sp, dt, snaps, today=today)
    except Exception as e:   # never stop the run for this
        report["warnings"].append(f"Business overview reading failed: {e}")

    # New stocks: a specific sub-sector of their own (joins an existing one, or a new one is made) - saved in subsectors.json
    try:
        sub_new(sp, dt, snaps, report)
    except Exception as e:   # never stop the run for this
        report["warnings"].append(f"Sub-sector for new stocks failed: {e}")

    # Newest results for the catalyst box (quarter numbers + price target) in results season - marks are not changed
    try:
        refresh_results(sp, dt, snaps, today)
    except Exception as e:   # never stop the run for this
        report["warnings"].append(f"Results refresh failed: {e}")
    # Management checklist numbers (18 Dec 2026): stocks whose saved page has no mg_ numbers yet are re-read, 30 a run
    try:
        mgmt_backfill((sp, dt, mr or {}), snaps, today)
    except Exception as e:   # never stop the run for this
        report["warnings"].append(f"Management numbers refresh failed: {e}")

    # Business announcements (orders, capacity, acquisitions...) filed on BSE / NSE since the last run (13 Nov 2026)
    if not storage.out_of_time():
        try:
            new_ann, ok_ann = announce.update(sp, dt, today)
            report["announcements"] = new_ann
            if not ok_ann:
                report["warnings"].append("Exchange announcements could not be read today — will try again next run")
        except Exception as e:   # never stop the run for this
            report["warnings"].append(f"Announcements reading failed: {e}")

    # Step 4 - price vs 200 EMA
    price_step(sp, dt, mr, settings, report, history, today, charts, mr_charts)


def price_step(sp, dt, mr, settings, report, history, today, charts, mr_charts, moves=True):
    """Step 4: newest prices, 200 EMA and chart data of SP, DT and MR. moves=False (3:50 PM chart update, 5 Dec 2026):
    only prices and charts are refreshed - SP <-> DT moves and messages stay with the 7 AM run."""
    period = int(settings.get("ema_period", 200))
    mr = {} if mr is None else mr     # MR stocks (5 Dec 2026): prices and charts kept fresh too, no list moves
    tick = {sym: prices.yahoo_ticker(sym, row.get("yahoo_override", ""))
            for sym, row in list(sp.items()) + list(dt.items()) + list(mr.items())}
    # older BSE history for stocks that also have a BSE code (joined in front of the NSE prices)
    older = {tick[sym]: f"{row['bse']}.BO" for sym, row in list(sp.items()) + list(dt.items()) + list(mr.items())
             if row.get("bse") and tick.get(sym, "").endswith(".NS")}
    try:
        px = prices.close_and_ema(sorted(set(tick.values())), period, older=older)
    except Exception as e:
        px = {}
        report["warnings"].append(f"Yahoo price download failed: {e}")
    res_by = {sym: px.get(t) for sym, t in tick.items()}

    # NSE ticker not on Yahoo but the stock has a BSE code (9 Dec 2026, e.g. Dr Agarwal's Eye: BSE only) -> Yahoo BSE
    bo = {}
    for sym, res in res_by.items():
        row = sp.get(sym) or dt.get(sym) or mr.get(sym)
        if not res and row.get("bse") and not tick[sym].endswith(".BO"):
            bo[sym] = f"{row['bse']}.BO"
    if bo:
        try:
            pb = prices.close_and_ema(list(bo.values()), period)
            for sym, t in bo.items():
                if pb.get(t):
                    res_by[sym] = pb[t]
        except Exception as e:
            report["warnings"].append(f"Yahoo BSE price download failed: {e}")

    # Yahoo history wrong or short (30 Dec 2026, Tanfac: placeholder prices before its NSE listing, Yahoo BSE gone)
    # -> the BSE daily price files the robot keeps fill the missing / wrong days
    for sym, res in res_by.items():
        row = sp.get(sym) or dt.get(sym) or mr.get(sym)
        if res and row.get("bse"):
            try:
                res_by[sym] = prices.fix_with_bse(res, row["bse"], period)
            except Exception as e:   # never stop the run for this
                report["warnings"].append(f"BSE price check {sym}: {e}")

    # Not on Yahoo (common for BSE / SME stocks) -> use Screener.in's own price chart
    for sym, res in res_by.items():
        if res:
            continue
        row = sp.get(sym) or dt.get(sym) or mr.get(sym)
        if not row.get("screener_id"):
            m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
            if m and m.get("_company_id"):
                row["screener_id"] = m["_company_id"]
                set_codes(row, m)
        res_by[sym] = prices.screener_close_and_ema(row.get("screener_id"), period)

    # Real candles (open/high/low) for closes-only stocks, from the NSE / BSE daily price files
    need = {}
    for sym, res in res_by.items():
        if res and len(res) > 3 and res[3] and "o" not in res[3]:
            row = sp.get(sym) or dt.get(sym) or mr.get(sym)
            need[sym] = {"nse": row.get("nse", ""), "bse": row.get("bse", "")}
    if need:
        try:
            days, warns = bhav.enrich(need, {s_: res_by[s_][3] for s_ in need})
            report["warnings"].extend(warns)
            print(f"Exchange price files: {days} day(s) downloaded for {len(need)} stock(s)")
        except Exception as e:  # never stop the run for this
            report["warnings"].append(f"Exchange price files failed: {e}")
    try:
        bhav.remove_unused(set(sp) | set(dt) | set(mr))
    except OSError:
        pass

    short = int(settings.get("new_listing_ema", 20))
    for sym in list(sp):
        res = res_by.get(sym)
        if not res:
            report["no_price"].append((sym, sp[sym]["name"]))
            continue
        if len(res) > 3 and res[3]:
            charts[sym] = res[3]
        close, ema, basis = judge(res, period, short)
        sp[sym].update(last_close=close, ema200=ema if ema is not None else "", ema_basis=basis or "")
        if basis != period:
            report["new_listing"].append((sym, sp[sym]["name"], f"close {close:g}" +
                                          (f" vs {short} EMA {ema:g} → SP" if ema is not None and close >= ema else
                                           f" vs {short} EMA {ema:g} → DT" if ema is not None else " (too new for any EMA)")))
        if ema is None or not moves:
            continue
        if close < ema:
            dt[sym] = sp.pop(sym)
            report["to_dt"].append((sym, dt[sym]["name"], f"close {close:g} < {basis} EMA {ema:g}"))
            history.append({"date": today, "symbol": sym, "name": dt[sym]["name"], "action": "SP -> DT",
                            "reason": f"close {close:g} below {basis} EMA {ema:g}" + (" (new listing)" if basis != period else "")})

    for sym in list(dt):
        if sym not in res_by:
            continue
        res = res_by.get(sym)
        if not res:
            report["no_price"].append((sym, dt[sym]["name"]))
            continue
        if len(res) > 3 and res[3]:
            charts[sym] = res[3]
        close, ema, basis = judge(res, period, short)
        dt[sym].update(last_close=close, ema200=ema if ema is not None else "", ema_basis=basis or "")
        if basis != period and not any(sym == x[0] for x in report["to_dt"]):
            report["new_listing"].append((sym, dt[sym]["name"], f"close {close:g}" +
                                          (f" vs {short} EMA {ema:g}" if ema is not None else " (too new for any EMA)")))
        if ema is None:
            continue
        if not moves:
            continue
        if dt[sym].get("rs_dt"):   # moved to DT for weak 3-month RS: waits for a monthly review with RS above 80 (30 Nov 2026)
            continue
        if settings.get("move_dt_back_to_sp", True) and close > ema and not any(sym == x[0] for x in report["to_dt"]):
            sp[sym] = dt.pop(sym)
            report["to_sp"].append((sym, sp[sym]["name"], f"close {close:g} > {basis} EMA {ema:g}"))
            history.append({"date": today, "symbol": sym, "name": sp[sym]["name"], "action": "DT -> SP",
                            "reason": f"close {close:g} back above {basis} EMA {ema:g}" + (" (new listing)" if basis != period else "")})
    for sym in list(mr):          # MR: only the price, 200 EMA and chart are updated (moves happen at the monthly review)
        res = res_by.get(sym)
        if not res:
            continue
        if len(res) > 3 and res[3] and mr_charts is not None:
            mr_charts[sym] = res[3]
        close, ema, basis = judge(res, period, short)
        mr[sym].update(last_close=close, ema200=ema if ema is not None else "", ema_basis=basis or "")
    report["price_date"] = max((v[2] for v in res_by.values() if v),
                               key=lambda d: _DT.strptime(d, "%d %b %Y"), default="")


CLASSIFY_PER_RUN = 60


def sub_new(sp, dt, snaps, report):
    """Give every listed stock without a specific sub-sector one (sectors.assign) and save data/subsectors.json."""
    override = storage.load_json(sectors.OVERRIDE_FILE, {}) or {}
    listed = list(sp) + list(dt)
    hand = [c for c in listed if c in override and "auto" not in (override[c][2:] if isinstance(override[c], list) else [])]
    read = sum(1 for c in hand if (snaps.get(c) or {}).get("sector_path"))
    if hand and read < 0.9 * len(hand):
        return []     # first week: the Screener industries of the hand-grouped stocks are still being read (they teach the grouping)
    made = sectors.assign(listed, snaps, override)
    if made:
        storage.save_json(sectors.OVERRIDE_FILE, override)
        names = {**{k: v.get("name") for k, v in dt.items()}, **{k: v.get("name") for k, v in sp.items()}}
        report["sub_sectors"] = [(c, names.get(c) or c, f"{sub} ({sec})" + (" · new sub-sector" if new else ""))
                                 for c, sec, sub, new in made]
    return made


def classify(sp, dt, snaps, limit=CLASSIFY_PER_RUN, override=None):
    """Stocks marked before 12 Nov 2026 have no Screener classification yet: read their Screener page once (max `limit`
    a run). New stocks get it with their marks."""
    override = storage.load_json(sectors.OVERRIDE_FILE, {}) if override is None else override
    n = 0
    # stocks not grouped yet first; grouped ones are read too (their Screener industry teaches the grouping of new stocks)
    order = sorted([(sym, row) for items in (sp, dt) for sym, row in items.items()], key=lambda x: x[0] in override)
    for sym, row in order:
        snap = snaps.get(sym)
        if snap is None or "sector_path" in snap or n >= limit or storage.screener_blocked():
            continue
        n += 1
        m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
        if m:
            snap["sector_path"] = m.get("sector_path") or ["", "", "", ""]   # no classification on the page: not asked again
            if m.get("_quarters"):
                snap["quarters"] = m["_quarters"]
    return n


ABOUT_REFRESH_DAYS = 7


def read_about(sp, dt, snaps, limit=CLASSIFY_PER_RUN, today=None):
    """Stocks whose saved Screener data has no "about" text yet (read before 30 Nov 2026): read their page once
    (max `limit` a run, SP first). A page without the text saves "" so it is not asked again.
    7 Dec 2026 (Sacheen): once every stock has the text, it is refreshed weekly - stocks whose text is 7+ days old
    are read again (oldest first, same limit a run)."""
    missing = any("about" not in snaps[s] for s in list(sp) + list(dt) if snaps.get(s) is not None)
    old = (_DT.strptime(today, "%Y-%m-%d") - timedelta(days=ABOUT_REFRESH_DAYS)).strftime("%Y-%m-%d") if today else None
    order = [(sym, row) for items in (sp, dt) for sym, row in items.items()]
    if not missing and old:   # weekly refresh: oldest text first
        order.sort(key=lambda x: (snaps.get(x[0]) or {}).get("about_at", ""))
    n = 0
    for sym, row in order:
            snap = snaps.get(sym)
            # with Sacheen's Screener login: also read once for Screener's "Expected quarterly" numbers
            need_exq = fx.logged_in() and "exq_read" not in snap if snap is not None else False
            stale = bool(not missing and old and snap is not None and snap.get("about_at", "") <= old)
            if snap is None or ("about" in snap and not need_exq and not stale) or n >= limit or storage.screener_blocked():
                continue
            n += 1
            m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
            if m:
                snap["about"] = m.get("about", "")
                if today:
                    snap["about_at"] = today
                for k_ in ("exq_sales_g", "exq_profit_g", "exq_op", "exq_profit", "exq_eps", "exq_sales"):
                    if m.get(k_) is not None:
                        snap[k_] = m[k_]
                if fx.logged_in():
                    snap["exq_read"] = 1
    return n


RESULTS_REFRESH_PER_RUN, RESULTS_REFRESH_DAYS = 40, 3


def _results_due(snap, today):
    """True when a newer quarter / half-year may be out: the latest saved one ended 4+ months ago
    (Jun results when it is Nov, Mar results when it is Nov, ...) and the page was last read 3+ days ago."""
    q = (snap.get("quarters") or {}).get("t") or []
    last = fx._month_index(q[-1]) if q else None
    now = _DT.strptime(today, "%Y-%m-%d")
    if last is None or now.year * 12 + now.month - last < 4:
        return False
    return _days_since(str(snap.get("as_of") or "2000-01-01"), today) >= RESULTS_REFRESH_DAYS


def refresh_results(sp, dt, snaps, today, limit=RESULTS_REFRESH_PER_RUN):
    """Results season: re-read the Screener page of stocks whose saved results are a period behind (max `limit` a run)
    so the catalyst box shows the latest quarter. Only the saved Screener numbers change - marks stay until the review."""
    n = 0
    for items in (sp, dt):
        for sym, row in items.items():
            snap = snaps.get(sym)
            if not snap or n >= limit or storage.screener_blocked() or not (_results_due(snap, today) or snap.get("refetch")):
                continue
            n += 1
            m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
            if m and fx.completeness(m) >= 3:
                snaps[sym] = fx.snapshot(m, today)
            else:
                snap["as_of"] = today      # page not readable today: try again in 3 days
    return n


MGMT_BACKFILL_PER_RUN = 30


def mgmt_backfill(lists, snaps, today, limit=MGMT_BACKFILL_PER_RUN):
    """Re-read the Screener page of stocks saved before the management + business checklist numbers existed (mg_v < 2)."""
    n = 0
    for items in lists:
        for sym, row in items.items():
            snap = snaps.get(sym)
            if snap is None:            # MR stocks had no saved page before 18 Dec 2026
                snap = snaps[sym] = {}
            if (snap.get("mg_v") or 0) >= 3 or n >= limit or storage.screener_blocked():   # 3 = management + business + cash tax
                continue
            if snap.get("mg_try") == today:
                continue
            n += 1
            m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
            if m and fx.completeness(m) >= 3:
                new = fx.snapshot(m, today)
                for k in ("about", "about_at", "exq_read"):      # keep what other steps saved
                    if k in snap and k not in new:
                        new[k] = snap[k]
                new.setdefault("mg_v", 1)
                snaps[sym] = new
            else:
                snap["mg_try"] = today
    return n


def _days_since(a, b):
    try:
        return (_DT.strptime(b, "%Y-%m-%d") - _DT.strptime(a, "%Y-%m-%d")).days
    except ValueError:
        return 99


def set_codes(row, m):
    """NSE symbol and BSE code shown on the dashboard (read from the Screener page)."""
    if m:
        row["nse"] = m.get("_nse") or row.get("nse", "")
        row["bse"] = m.get("_bse") or row.get("bse", "")


def judge(res, period, short=20):
    """(close, ema, basis). Normal stocks: the 200 EMA. New listings with under 200 trading days:
    the 20 EMA from their own price history. Too new even for that: (close, None, None)."""
    close, ema = res[0], res[1]
    if ema is not None:
        return close, ema, period
    hist = res[3] if len(res) > 3 and res[3] else {}
    closes = [c for c in hist.get("c", []) if c is not None]
    if len(closes) >= short:
        import pandas as pd
        e = pd.Series(closes, dtype=float).ewm(span=short, adjust=True).mean().iloc[-1]
        return close, round(float(e), 2), short
    return close, None, None


# ----------------------------------------------------------------- Step 5
def _slow_growth(m, rules_cfg, key):
    """Reason text when the stock fails the profit growth rule (11 Nov 2026), else None:
    TTM profit growth below 20% fails - unless the latest quarter's profit growth (vs the same quarter last year)
    is above profit_growth_qtr_exception in config/rules.yaml (20% since 17 Dec 2026). TTM growth not known (no number
    on the page): never removed for that."""
    level = rules_cfg.get(key)
    g = (m or {}).get("profit_growth_ttm")
    if level in (None, "", 0) or g is None or g >= float(level):
        return None
    q_level = rules_cfg.get("profit_growth_qtr_exception")
    q = (m or {}).get("profit_growth_qtr_yoy")
    if q_level not in (None, "", 0) and q is not None and q > float(q_level):
        return None                       # slow year, but the latest quarter is strong: kept / added
    txt = f"TTM profit growth {g:g}% (need {float(level):g}% or more)"
    if q_level not in (None, "", 0):
        txt += f" and latest quarter profit growth {'not comparable' if q is None else f'{q:g}%'} (need above {float(q_level):g}%)"
    return txt


def _no_guidance_growth(code, m, snap, rules_cfg, catalysts=None):
    """New stock WITHOUT revenue guidance in Claude's catalyst notes (rule of 21 Nov 2026): it is added only when its
    TTM profit growth is at least new_stock_no_guidance_min_profit_growth (25%). Returns the reason text when it fails,
    else None. TTM growth not known: fails (nothing to check it with)."""
    level = rules_cfg.get("new_stock_no_guidance_min_profit_growth")
    if level in (None, "", 0):
        return None
    try:
        if guided_growth(code, snap, catalysts) is not None:
            return None                       # guidance given: the guidance rule decides
    except Exception:
        pass
    g = (m or {}).get("profit_growth_ttm")
    if g is not None and g >= float(level):
        return None
    return (f"no revenue guidance, and TTM profit growth {'not known' if g is None else f'{g:g}%'} "
            f"(need {float(level):g}% or more without guidance)")


def _fy_base(snap):
    """Last full financial year (Apr-Mar) added up from the quarterly results saved in the snapshot:
    (year it ends, sales) - e.g. (2026, 521.0) for FY26 - or (None, None)."""
    q = (snap or {}).get("quarters") or {}
    t, s = q.get("t") or [], q.get("sales") or []
    if not t or len(s) != len(t):
        return None, None
    half = str((snap or {}).get("result_period_months", "")) == "6"
    for i in range(len(t) - 1, -1, -1):
        mo, _, yr = str(t[i]).partition(" ")
        if mo != "Mar" or not yr.isdigit():
            continue
        y = int(yr)
        need = [f"Sep {y - 1}", f"Mar {y}"] if half else [f"Jun {y - 1}", f"Sep {y - 1}", f"Dec {y - 1}", f"Mar {y}"]
        if not all(x in t for x in need):
            return None, None
        vals = [s[t.index(x)] for x in need]
        return (y, float(sum(vals))) if all(v is not None for v in vals) else (None, None)
    return None, None


def guided_growth(code, snap, catalysts=None):
    """Yearly revenue growth % from management's guidance that Claude saved in data/catalysts.json
    ("guide": {"rev": {"fy": "FY27", "pct": [lo, hi]} or {"fy", "cr": [lo, hi]}}), or None when not given.
    Range: the middle is used. Rupee guidance: % vs last full year (FY26) from the saved quarterly results;
    guidance for a later year (e.g. FY28 vs FY26) is turned into a yearly rate (CAGR). Rule of 13 Nov 2026."""
    if catalysts is None:
        catalysts = storage.load_json("catalysts.json", {}) or {}
    g = (((catalysts.get(code) or {}).get("guide") or {}).get("rev")) or {}
    mid = lambda a: None if not a else (float(a[0]) + float(a[1])) / 2 if len(a) > 1 and a[1] is not None else float(a[0])  # noqa: E731
    if g.get("pct"):
        return round(mid(g["pct"]), 2)
    if g.get("cr"):
        y0, base = _fy_base(snap)
        fy = str(g.get("fy", ""))
        if not base or base <= 0 or not fy.upper().startswith("FY") or not fy[2:].isdigit():
            return None
        n = (2000 + int(fy[2:])) - y0
        if n < 1:
            return None
        return round(((mid(g["cr"]) / base) ** (1 / n) - 1) * 100, 2)
    return None


def _delivered(m, rules_cfg):
    """4 Dec 2026 (Sacheen): guidance can be below 20% while management actually delivers 20%+.
    True when the real TTM sales growth is at least monthly_min_revenue_guidance, so low guidance is ignored."""
    level, g = rules_cfg.get("monthly_min_revenue_guidance"), m.get("sales_growth_ttm")
    try:
        return bool(level) and g is not None and float(g) >= float(level)
    except (TypeError, ValueError):
        return False


def _low_cash_tax(m, rules_cfg):
    """24 Dec 2026 (Sacheen): cash tax paid (cash flow) / tax expense (P&L) over 3 years must be ABOVE min_cash_tax_ratio
    (0.6). Not known (no tax paid / Screener break-up missing) = not judged."""
    level = rules_cfg.get("min_cash_tax_ratio")
    ct = (m or {}).get("cash_tax_3y")
    if level in (None, "", 0) or ct is None:
        return None
    if ct > float(level):
        return None
    return f"cash tax only {ct:g}× the tax in the P&L (3 years, needs above {float(level):g})"


def _guided_high(code, snap, rules_cfg, catalysts=None):
    """16 Dec 2026 (Sacheen): TTM profit growth below 20% is forgiven when management's revenue guidance
    (current or next year, range = middle) is MORE than monthly_min_revenue_guidance (20%)."""
    level = rules_cfg.get("monthly_min_revenue_guidance")
    if level in (None, "", 0):
        return False
    try:
        g = guided_growth(code, snap, catalysts)
    except Exception:
        return False
    return g is not None and g > float(level)


def _low_guidance(code, snap, rules_cfg, key, catalysts=None):
    """Reason text when management's revenue guidance is below the level (15%), else None.
    No guidance saved / not comparable: never removed or blocked for that."""
    level = rules_cfg.get(key)
    if level in (None, "", 0):
        return None
    try:
        g = guided_growth(code, snap, catalysts)
    except Exception:
        return None
    if g is None or g >= float(level):
        return None
    return f"revenue guidance {g:+.1f}% a year (need {float(level):g}% or more)"


def rs_lists(rules_cfg):
    """Monthly Relative Strength check: (min RS, lists checked) - min 0 = off."""
    lists = rules_cfg.get("monthly_rs_lists", ["SP", "DT"]) or []
    return (float(rules_cfg.get("monthly_min_rs", 0) or 0), float(rules_cfg.get("monthly_min_rs3", 0) or 0),
            {str(x).upper() for x in lists})


def _price_side(sym, row):
    """SP (price above its 200 EMA) or DT for a stock coming back from MR; DT when the price is not known."""
    try:
        tick = (row.get("yahoo_override") or "").strip() or (f"{row['nse']}.NS" if row.get("nse") else f"{row.get('bse') or sym}.BO")
        got = prices.close_and_ema([tick]).get(tick)
        if got:
            row["last_close"], row["ema200"] = f"{got[0]:.2f}", f"{got[1]:.2f}"
            return "SP" if got[0] > got[1] else "DT"
    except Exception:
        pass
    return "DT"


def monthly(sp, dt, rules_cfg, today, report, history, snaps, charts=None, mr=None):
    """Monthly review. A stock that fails goes to the MR list (Monthly Removed, 4 Dec 2026) instead of being thrown
    away; MR stocks are checked with the same rules and come back to SP (price above the 200 EMA) or DT when they pass."""
    need = float(rules_cfg.get("monthly_pass", 7))
    min_rs, min_rs3, rs_in = rs_lists(rules_cfg)
    rs_skip = 0
    full = rules_cfg.get("full_marks", 11)
    drop_missing = str(rules_cfg.get("page_missing_monthly", "keep")).lower() == "remove"
    try:
        cats = storage.load_json("catalysts.json", {}) or {}   # Claude's notes incl. management guidance
    except Exception:
        cats = {}
    moved = set()
    lists = [("SP", sp), ("DT", dt)] + ([("MR", mr)] if mr is not None else [])
    mr_before = set(mr or {})
    for list_name, items in lists:
        for sym in list(items):
            if sym in moved or (list_name == "MR" and sym not in mr_before):
                continue        # moved a moment ago (SP -> DT for weak RS, or just put into MR): already checked
            moved.add(sym)
            row = items[sym]
            m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
            if m and fx.completeness(m) < 3:
                m = None  # page opened but has (almost) no numbers: blocked/changed page, never judge on it
            if not m:
                if drop_missing and not storage.screener_blocked():  # never remove because Screener blocked us
                    items.pop(sym)
                    report["removed"].append((sym, row["name"], f"{list_name}: Screener page not found"))
                    history.append({"date": today, "symbol": sym, "name": row["name"],
                                    "action": f"REMOVED from {list_name}", "reason": "Screener page not found"})
                else:
                    report["unchecked"].append((sym, row["name"], f"{list_name}: Screener page not found — kept"))
                continue
            if not row["name"] and m.get("_name"):
                row["name"] = m["_name"]
            got, out_of, marks = fx.score(m, rules_cfg)
            snaps[sym] = fx.snapshot(m, today)
            mk = f"{fx.on_full_scale(got, out_of, rules_cfg):g}/{full:g}"
            row.update(last_fund_check=today, fund_result=mk, marks_detail=detail_json(marks),
                       consolidated="yes" if "consolidated" in m.get("_path", "") else "no",
                       screener_id=m.get("_company_id", "") or row.get("screener_id", ""))
            set_codes(row, m)
            reason = None
            slow = _slow_growth(m, rules_cfg, "monthly_min_profit_growth")
            if not fx.passes(got, out_of, need, rules_cfg):
                reason = f"marks {mk} — missed: " + fx.short_reason(marks)
            elif slow and not _guided_high(sym, snaps[sym], rules_cfg, cats):   # TTM profit growth below 20% (rule of 11 Nov 2026); 16 Dec 2026: revenue guidance above 20% beats slow profit growth
                reason = f"marks {mk} OK, but {slow}"
            elif _low_guidance(sym, snaps[sym], rules_cfg, "monthly_min_revenue_guidance", cats) \
                    and not _delivered(m, rules_cfg):   # rule of 13 Nov 2026; 4 Dec 2026: actual TTM sales growth 20%+ beats low guidance
                reason = f"marks {mk} OK, but " + _low_guidance(sym, snaps[sym], rules_cfg, "monthly_min_revenue_guidance", cats)
            elif _low_cash_tax(m, rules_cfg):   # 24 Dec 2026: cash tax paid / tax in the P&L (3y) must be above 0.6
                reason = f"marks {mk} OK, but " + _low_cash_tax(m, rules_cfg)
            elif list_name != "MR" and (min_rs or min_rs3) and (list_name in rs_in or row.get("rs_dt")):   # RS (12-month and 3-month) must be above the levels
                try:
                    status, _, note = rs.check(sym, m, min_rs, chart=(charts or {}).get(sym), min_rs3=min_rs3)
                except Exception as e_:
                    status, note = "retry", f"RS check failed: {e_}"
                if status == "fail" and list_name == "SP":   # 30 Nov 2026: weak RS moves the stock to DT (not removed)
                    row["rs_dt"] = today
                    dt[sym] = items.pop(sym)
                    report["monthly_pass"] += 1
                    report.setdefault("rs_to_dt", []).append((sym, row["name"], f"marks {mk} OK, but {note}"))
                    history.append({"date": today, "symbol": sym, "name": row["name"], "action": "SP -> DT",
                                    "reason": f"3-month RS too low: {note}"})
                    continue
                if status == "fail" and not (row.get("rs_dt") and list_name not in rs_in):
                    reason = f"marks {mk} OK, but {note}"     # a DT stock in an RS-checked DT list is removed (as before)
                elif status == "pass" and row.get("rs_dt"):   # RS strong again: may go back to SP when above the 200 EMA
                    row["rs_dt"] = ""
                    report.setdefault("rs_ok_again", []).append((sym, row["name"], note))
                elif status == "retry":
                    rs_skip += 1   # RS not known today: never removed for that
                    report["unchecked"].append((sym, row["name"], f"{list_name}: {note} — kept"))
            if list_name == "MR":
                row["mr_checked"] = today
                if reason is None:          # passes again: back to SP or DT by its price vs the 200 EMA
                    to = _price_side(sym, row)
                    items.pop(sym)
                    row["mr_reason"], row["mr_date"], row["added_on"] = "", "", today
                    (sp if to == "SP" else dt)[sym] = row
                    report.setdefault("mr_back", []).append((sym, row["name"], f"MR -> {to}: marks {mk}, all monthly rules passed"))
                    history.append({"date": today, "symbol": sym, "name": row["name"], "action": f"MR -> {to}",
                                    "reason": f"passed the monthly review again (marks {mk})"})
                else:
                    row["mr_reason"] = reason
                continue
            if reason is None:
                report["monthly_pass"] += 1
            else:
                items.pop(sym)
                report["removed"].append((sym, row["name"], f"{list_name}: {reason}"))
                history.append({"date": today, "symbol": sym, "name": row["name"],
                                "action": f"{list_name} -> MR" if mr is not None else f"REMOVED from {list_name}", "reason": reason})
                if mr is not None:          # kept in MR: checked again at every monthly review
                    row.update(mr_reason=f"{list_name}: {reason}", mr_date=today, mr_checked=today, rs_dt="")
                    mr[sym] = row
    report["monthly_done"] = True


def rs_preview(sp, dt, rules_cfg, state, today, report, charts):
    """Once, after the monthly RS check was switched on: which SP / DT stocks have RS at or below the level
    (they would be removed at the next monthly review). Nothing is removed here."""
    min_rs, min_rs3, rs_in = rs_lists(rules_cfg)
    sig = f"{min_rs:g}/{min_rs3:g}/{','.join(sorted(rs_in))}"     # shown again once when the RS rules change
    if not (min_rs or min_rs3) or state.get("rs_preview_done") == sig or not charts:
        return
    rows, known, lose = [], 0, []
    for list_name, items in (("SP", sp), ("DT", dt)):
        if list_name not in rs_in:
            continue
        for sym, row in items.items():
            if not (charts.get(sym) or {}).get("t"):
                continue          # no prices today: not downloaded again just for the preview
            status, r, note = rs.check(sym, None, min_rs, chart=charts.get(sym), min_rs3=min_rs3)
            if status == "retry" and "BSE price files" in note:
                return            # market prices not available today: try again on the next run
            if r is not None:
                known += 1
                rows.append((list_name, status == "fail"))
                if status == "fail":
                    lose.append((r, sym, row["name"], f"{list_name} · {note}"))
    by = {ln: (sum(1 for l_, f in rows if l_ == ln and f), sum(1 for l_, _ in rows if l_ == ln)) for ln in ("SP", "DT")}
    report["rs_preview"] = {"min": min_rs, "min3": min_rs3, "by": by, "known": known,
                            "lose": [x[1:] for x in sorted(lose, key=lambda x: x[0])]}
    state["rs_preview_done"] = sig


# ----------------------------------------------------------------- report
def marks_preview(sp, dt, rules_cfg, state, today, report):
    """rules.yaml extra_marks: preview -> every SP / DT stock is checked once with the Business / Management / Future
    marks and the result is reported (nothing is removed). Unfinished stocks continue on the next run."""
    if fx.extra_mode(rules_cfg) != "preview":
        return
    sig = json.dumps([rules_cfg.get("extra_rules"), rules_cfg.get("auto_marks"), rules_cfg.get("monthly_pass")], sort_keys=True)
    old = storage.load_json("marks_preview.json", {})
    if old.get("signature") == sig and old.get("complete"):
        return   # already done for these rules
    rows = old.get("stocks", {}) if old.get("signature") == sig else {}
    need = float(rules_cfg.get("monthly_pass", 5))
    full = rules_cfg.get("full_marks", 11)
    for lst, items in (("SP", sp), ("DT", dt)):
        for sym, row in items.items():
            if sym in rows:
                continue
            if storage.screener_blocked():
                break
            m = fx.fetch_metrics(sym, row.get("consolidated", "yes") != "no")
            if not m or fx.completeness(m) < 3:
                continue
            g0, o0, items0 = fx.score(m, rules_cfg, extra=False)
            g1, o1, items1 = fx.score(m, rules_cfg, extra=True)
            new_items = items1[len(items0):]   # the Business / Management / Future checks
            rows[sym] = {"name": row.get("name") or sym, "list": lst,
                         "now": f"{fx.on_full_scale(g0, o0, rules_cfg):g}/{full:g}", "now_pass": fx.passes(g0, o0, need, rules_cfg),
                         "new": f"{fx.on_full_scale(g1, o1, rules_cfg):g}/{full:g}", "new_pass": fx.passes(g1, o1, need, rules_cfg),
                         "checks": {lab: [got, out, det] for lab, got, out, det in new_items}}
    total = len(sp) + len(dt)
    done = len(rows)
    storage.save_json("marks_preview.json", {"signature": sig, "as_of": today, "complete": done >= total,
                                             "stocks": rows, "total": total})
    if done < total:
        report["warnings"].append(f"New marks preview: {done} of {total} stocks checked so far — the rest on the next run")
        return
    now_ok = sum(1 for r in rows.values() if r["now_pass"])
    new_ok = sum(1 for r in rows.values() if r["new_pass"])
    lose = sorted([(s, r) for s, r in rows.items() if r["now_pass"] and not r["new_pass"]], key=lambda x: x[0])
    gain = sum(1 for r in rows.values() if r["new_pass"] and not r["now_pass"])
    per = {}
    for r in rows.values():
        for lab, (got, out, _) in r["checks"].items():
            if out:
                per.setdefault(lab, [0, 0])
                per[lab][0] += got >= out
                per[lab][1] += 1
    report["marks_preview"] = {"total": total, "now_ok": now_ok, "new_ok": new_ok, "gain": gain,
                               "lose": [(s, r["name"], f"{r['list']} · now {r['now']} → new {r['new']}") for s, r in lose],
                               "per_check": {k: f"{a} of {b}" for k, (a, b) in per.items()}}


def market_years(mood, this_year):
    """Nifty Smallcap 100 change per calendar year -> bull (>= +15%), bear (<= -10%) or sideways."""
    out = {}
    if not mood or not mood.t:
        return {"years": out}
    for y in range(this_year - 9, this_year + 1):
        pts = [(d, c) for d, c in zip(mood.t, mood.c) if d[:4] == str(y)]
        prev = [c for d, c in zip(mood.t, mood.c) if d < f"{y}-01-01"]
        if len(pts) < 20 or not prev:
            continue
        chg = (pts[-1][1] / prev[-1] - 1) * 100
        above = sum(1 for d, _ in pts if (mood.on(d) or (False,))[0]) / len(pts) * 100
        out[str(y)] = {"change": round(chg, 1), "above_ema50_days_pct": round(above),
                       "phase": "bull" if chg >= 15 else "bear" if chg <= -10 else "sideways", "partial": y == this_year}
    return {"years": out, "index_from": mood.t[0]}


def _per_year(final, capital, years):
    try:
        return ((final / capital) ** (1 / max(years, 0.5)) - 1) * 100
    except (TypeError, ZeroDivisionError, ValueError):
        return None


def strategy_check(strat_cfg, book, bt, ub, today):
    """Telegram lines: each ON strategy since it was switched on, next to what its backtest expected."""
    L = []
    for st in strat_cfg.get("strategies", []):
        sid = st.get("id")
        if not st.get("on") or st.get("type") not in strategy.TRADING_TYPES or not st.get("on_since"):
            continue
        days = _days_since(st["on_since"], today) or 0
        if days < 20:
            continue  # too early to say anything
        cap = (book.get("capital") or {}).get(sid) or {}
        start, eq = cap.get("start") or st.get("capital", strategy.DEF_CAPITAL), cap.get("equity")
        closed = [t for t in book.get("closed", []) if t.get("strategy") == sid]
        wins = sum(1 for t in closed if t.get("pnl", 0) > 0)
        n_open = sum(1 for t in book.get("open", []) if t.get("strategy") == sid)
        if st.get("list") == "GROWTH":
            x = (ub.get("strategies") or {}).get(sid) or {}
            p, since = x.get("period") or {}, x.get("since")
            yrs = (_days_since(since, ub.get("as_of", today)) or 365) / 365.25 if since else 1
            exp = _per_year(p.get("final"), p.get("capital"), yrs)
        else:
            p = (bt.get(sid) or {}).get("last2y") or {}
            exp = _per_year(p.get("final"), p.get("capital"), 2)
        months = days / 30.4
        live = (eq / start - 1) * 100 if eq and start else 0.0
        L.append(f"• <b>{html.escape(st.get('name', sid))}</b> — {months:.1f} months: <b>{live:+.1f}%</b> "
                 f"(₹{eq or start:,.0f}) · {len(closed)} closed, win {wins / len(closed) * 100:.0f}%" if closed else
                 f"• <b>{html.escape(st.get('name', sid))}</b> — {months:.1f} months: <b>{live:+.1f}%</b> (₹{eq or start:,.0f}) · no closed trade yet")
        L[-1] += f" · {n_open} open"
        if exp is not None:
            so_far = ((1 + exp / 100) ** (months / 12) - 1) * 100
            gap = live - so_far
            verdict = "✅ on track" if gap >= -5 else "⚠️ behind the backtest" if gap >= -12 else "🔴 well behind the backtest"
            L[-1] += f"\n   backtest: about {exp:+.0f}% a year → {so_far:+.1f}% expected so far · {verdict}"
    return L


def strategy_lines(st):
    """One block per strategy that is ON: capital, buys, sells, skipped breakouts, setups for today."""
    names = st.get("names") or {}
    sids = list(dict.fromkeys(list((st.get("capital") or {}).keys()) + [e.get("strategy") for e in st.get("entries", []) + st.get("exits", [])]))
    L = []
    h = st.get("health")
    if h:
        lab = strategy.HEALTH_LABEL.get(h["status"], h["status"])
        if h["status"] == "waiting":
            L += ["", f"🩺 <b>Smallcap market health</b>: {lab} — the Edge factor starts with your first closed paper trade "
                      f"(a verdict from {h['min']} trades)"]
        else:
            ed = "no losses yet" if h["edge"] is None else f"<b>{h['edge']:g}</b>"
            L += ["", f"🩺 <b>Smallcap market health</b>: {lab} · Edge factor {ed}",
                  f"Last {h['trades']} closed paper trades: won {h['win_pct']:g}% ({h['wins']} of {h['trades']}) · "
                  f"avg gain +{h['avg_gain']:g}% · avg loss −{h['avg_loss']:g}%  (Healthy above {h['good']:g}, Weak below {h['weak']:g})"]
    for sid in [x for x in sids if x]:
        L += ["", f"🎯 <b>{html.escape(str(names.get(sid, sid)))}</b> (paper trading)"]
        md = (st.get("mood") or {}).get(sid)
        if md:
            L.append(f"🧭 Smallcap 100 {md['close']:,.0f} {'above' if md['above'] else 'below'} EMA 50 {md['ema50']:,.0f} → "
                     f"open trades follow <b>{md['rules']}</b> exits today")
        c = (st.get("capital") or {}).get(sid)
        if c:
            gain = c["equity"] - c["start"]
            L.append(f"💰 Capital ₹{c['equity']:,.0f} ({gain / c['start'] * 100:+.1f}%) · in trades ₹{c['invested']:,.0f} · "
                     f"free ₹{c['cash']:,.0f} · next trade ₹{c['equity'] * c['pct'] / 100:,.0f} ({c['pct']:g}%)")
        for e in [x for x in st.get("guard", []) if x.get("strategy") == sid]:
            if e["change"] == "paused":
                L.append(f"⛔ <b>SAFETY PAUSE</b>: money ₹{e['equity']:,.0f} is {strategy.PAUSE_DD * 100:g}%+ below its highest ₹{e['peak']:,.0f} — "
                         "no new buys until the Smallcap 100 closes above its EMA 50 (open trades keep their stops and exits)")
            else:
                L.append(f"▶️ <b>Buying again</b>: Smallcap 100 is back above its EMA 50 (safety pause ended)")
        gd = (st.get("guard_now") or {}).get(sid) or {}
        if gd.get("paused") and not any(x.get("strategy") == sid for x in st.get("guard", [])):
            L.append(f"⛔ Safety pause since {gd.get('since', '')}: no new buys (money {gd.get('fall_pct', 0):g}% below its highest)")
        n0 = len(L)
        for e in [x for x in st.get("entries", []) if x.get("strategy") == sid]:
            L.append(f"🟢 {'ADD (half size)' if e.get('add') else 'BUY'} {html.escape(e['name'])} ({e['symbol']}) {e['qty']} @ ₹{e['price']:g} · stop ₹{e['stop']:g} · target ₹{e['target']:g}"
                     + (f" · {html.escape(e['regime'].split(' → ')[-1])}" if e.get("regime") else ""))
        for e in [x for x in st.get("switched", []) if x.get("strategy") == sid]:
            L.append(f"🔁 {html.escape(e['name'])} ({e['symbol']}) now follows <b>{e['to'].capitalize()}</b> exits"
                     + (f" · new target ₹{e['target']:g}" if e.get("target") else ""))
        for e in [x for x in st.get("exits", []) if x.get("strategy") == sid]:
            L.append(f"{'✅' if e['pnl'] >= 0 else '🔴'} SELL {html.escape(e['name'])} ({e['symbol']}) {e['qty']} @ ₹{e['price']:g} — "
                     f"{html.escape(e['reason'])} · P&amp;L ₹{e['pnl']:+,.0f}")
        for x in [x for x in st.get("skipped", []) if x.get("strategy", sid) == sid]:
            L.append(f"⏭ Skipped {html.escape(x['name'])} ({x['symbol']}) — {'add-on ' if x.get('add') else ''}breakout, but no free capital")
        for x in [x for x in st.get("gap_skips", []) if x.get("strategy", sid) == sid]:
            L.append(f"⏭ Skipped {html.escape(x['name'])} ({x['symbol']}) — opened ₹{x['open']:g}, more than {x.get('gap_pct', 3):g}% above resistance (max ₹{x['max_open']:g})")
        items = (st.get("setups") or {}).get(sid) or []
        if items:
            L.append("⏳ <b>Setups for today</b> (buy-stop orders):")
            L += [f"• {'ADD · ' if x.get('add') else ''}{html.escape(x['name'])} ({x['symbol']}) — buy above ₹{x['buy_above']:g}"
                  + (f" (no buy if it opens above ₹{x['max_open']:g})" if x.get("max_open") else "") + f", stop ₹{x['stop']:g}, "
                  f"qty {x['qty']} (risk {x['risk_pct']:g}%)" for x in items[:15]]
        if len(L) == n0:
            L.append("No entries, exits or setups today.")
    return L


def build_message(r, sp, dt, today_label, dashboard_url=""):
    L = [f"📊 <b>TechnoFunda Watchlist</b> — {today_label}"]
    if r.get("price_date"):
        L.append(f"<i>Prices as of {r['price_date']} close</i>")
    if "email_total" in r:
        L += ["", f"📥 Stocks in Screener emails: <b>{r['email_total']}</b> "
                  f"(already in SP/DT: {r['already_listed']})"]
        parts = [f"{k}: {v}" for k, v in r.get("per_alert", {}).items() if v]
        if parts:
            L.append("   " + " | ".join(parts))
        L.append(f"🔎 Fundamental marks checked: {len(r['added']) + len(r['rejected'])} → passed {len(r['added'])}")

    def block(title, items, show_reason=True):
        if items:
            L.extend(["", title] + [tg.stock_line(s, n, why if show_reason else "") for s, n, why in items])

    block("➕ <b>Added to SP</b>", r["added"])
    block("👤 <b>Investor moves in your SP / DT stocks</b>", r.get("investor_moves") or [])
    block("🔻 <b>Moved SP → DT</b> (closed below 200 EMA, or 20 EMA for new listings)", r["to_dt"])
    block("🔼 <b>Moved DT → SP</b> (back above 200 EMA / 20 EMA)", r["to_sp"])
    if r.get("monthly_done"):
        L += ["", f"🗓 <b>Monthly fundamental review</b>: {r['monthly_pass']} passed, {len(r['removed'])} removed"]
        block("📤 <b>Moved to MR</b> (failed the monthly review: marks below 5.9/13, TTM profit growth below 20% (unless revenue guidance is above 20%) or revenue guidance below 20% while actual TTM sales growth is also below 20% – checked again every month)", r["removed"])
        block("♻️ <b>Back from MR</b> (passed the monthly review again)", r.get("mr_back") or [])
        block("🔻 <b>Moved SP → DT for weak 3-month RS</b> (stay in DT until a later monthly review finds RS above 80)", r.get("rs_to_dt") or [])
        block("✅ <b>3-month RS strong again</b> (can go back to SP when above the 200 EMA)", r.get("rs_ok_again") or [])
    block("🆕 <b>Marks updated</b> (added by hand, or data was missing before)", r["first_marked"])
    block("⚠️ <b>Could not check</b>", r["unchecked"])
    if r["new_listing"]:
        L += ["", "🆕 <b>New listings</b> (under 200 trading days → judged on the 20 EMA instead)"] + \
             [tg.stock_line(s, n, why) for s, n, why in r["new_listing"]]
    if r["no_price"]:
        L += ["", "⚠️ No price data (EMA not checked): " + html.escape(", ".join(s for s, _ in r["no_price"]))]
    if r["rejected"] and len(r["rejected"]) <= 15:
        L += ["", "🚫 Below pass marks (not added): " + html.escape(", ".join(f"{n or s} {why}" for s, n, why in r["rejected"]))]
    for w in r["warnings"]:
        L.append(f"⚠️ {html.escape(str(w))}")
    if not any([r["added"], r["to_dt"], r["to_sp"], r["removed"]]):
        L += ["", "No changes today."]
    mp = r.get("marks_preview")
    if mp:
        L += ["", "🧪 <b>New marks preview</b> (Business / Management / Future — nothing changed yet)",
              f"Your {mp['total']} SP + DT stocks: pass now <b>{mp['now_ok']}</b> → with the new marks <b>{mp['new_ok']}</b>"
              f" ({len(mp['lose'])} would drop out, {mp['gain']} would newly pass)",
              "Stocks passing each new check: " + html.escape(" · ".join(f"{k}: {v}" for k, v in mp["per_check"].items()))]
        if mp["lose"]:
            L += ["Would be removed at the monthly review:"] + [tg.stock_line(s, n, why) for s, n, why in mp["lose"][:40]]
        L.append("To use them: set <code>extra_marks: on</code> in config/rules.yaml (or tell Claude).")
    if r.get("announcements"):
        an = r["announcements"]
        L += ["", f"📢 <b>Business announcements</b> ({len(an)}) — Claude checks them and adds real catalysts to the Catalyst notes"] + \
             [tg.stock_line(s_, n_, why) for s_, n_, why, _u in an[:20]]
        if len(an) > 20:
            L.append(f"… and {len(an) - 20} more (see the Catalyst window on the dashboard)")
    if r.get("sub_sectors"):
        L += ["", "🏷 <b>Sub-sector given</b> (automatic — ask Claude to make it more specific)"] + \
             [tg.stock_line(s_, n_, why) for s_, n_, why in r["sub_sectors"][:25]]
        if len(r["sub_sectors"]) > 25:
            L.append(f"… and {len(r['sub_sectors']) - 25} more")
    rp = r.get("rs_preview")
    if rp:
        counts = " · ".join(f"{ln}: <b>{a}</b> of {b}" for ln, (a, b) in rp["by"].items() if b)
        lv = " and ".join(x for x in (f"RS above {rp['min']:g}" if rp.get("min") else "",
                                      f"3-month RS above {rp['min3']:g}" if rp.get("min3") else "") if x)
        L += ["", f"🧪 <b>Relative Strength preview</b> (nothing removed yet) — stocks failing {lv}:",
              f"{counts or 'none'} stocks (RS worked out for {rp['known']})",
              "These will be removed at the monthly review if their RS is still low then:"]
        L += [tg.stock_line(s_, n_, why) for s_, n_, why in rp["lose"][:40]]
        if len(rp["lose"]) > 40:
            L.append(f"… and {len(rp['lose']) - 40} more")
    if r.get("strategy_check"):
        L += ["", "📅 <b>Monthly paper-trading check</b> (live result vs backtest)"] + r["strategy_check"]
    st = r.get("strategy")
    if st:
        L += strategy_lines(st)
    L += ["", f"📋 <b>SP: {len(sp)}</b> stocks | <b>DT: {len(dt)}</b> stocks"]
    if r.get("monthly_done") or r.get("send_full_list"):
        for name, items in (("SP", sp), ("DT", dt)):
            if items:
                L += ["", f"<b>{name} list</b>"] + [tg.stock_line(s, items[s]["name"]) for s in sorted(items)]
    if dashboard_url:
        L += ["", f'🖥 <a href="{dashboard_url}">Open dashboard</a>']
    return "\n".join(L)


def run_rs_only(sp, dt, rules_cfg, today, now):
    import rs_scan
    res = rs_scan.run(today)
    print("RS scanner:", res.get("error") or f"{res.get('count')} leaders, prices of {(res.get('index') or {}).get('date')}")
    summary = {**storage.load_json("last_run.json", {}), "rs_at": now.strftime("%d %b %Y, %I:%M %p IST")}
    storage.save_json("last_run.json", summary)
    try:
        web.build(sp, dt, summary, storage.load_history(), {**rules_cfg, "_repo": os.getenv("GITHUB_REPOSITORY", "")},
                  snaps=storage.load_json("fundamentals.json", {}), alerts=storage.load_json("alerts.json", {}),
                  strategies={"settings": strategy.load_settings(), "book": storage.load_json("strategy_trades.json", {}),
                              "backtest": storage.load_json("strategy_backtest.json", {}),
                              "universe": storage.load_json("universe_backtest.json", None), "log": storage.load_trade_log()})
    except Exception as e:
        print("Dashboard build failed:", e)


def main():
    mode = (sys.argv[1] if len(sys.argv) > 1 else "auto").lower()
    settings, rules_cfg = cfg("settings.yaml"), cfg("rules.yaml")
    now = datetime.now(IST)
    today = now.strftime("%Y-%m-%d")
    sp, dt = storage.load_list("SP"), storage.load_list("DT")
    mr = storage.load_list("MR")          # Monthly Removed (4 Dec 2026): checked again at each monthly review
    state, history = storage.load_state(), []
    both = set(sp) & set(dt)
    snaps = storage.load_json("fundamentals.json", {})
    charts, mr_charts = {}, {}
    report = {k: [] for k in ("added", "rejected", "to_dt", "to_sp", "removed", "unchecked", "no_price",
                              "warnings", "first_marked", "new_listing")}
    report["monthly_pass"] = 0
    report["send_full_list"] = mode == "list"
    for sym in sorted(both):  # a stock can be in only one list
        dt.pop(sym)
        report["warnings"].append(f"{sym} was in both SP and DT — kept it in SP only")

    if mode == "login":     # Screener login key test only (30 Dec 2026)
        fx.login_check()
        return
    if mode == "rs":        # 7:15 PM Mon-Fri (28 Dec 2026): RS scanner with today's close + the website, nothing else
        run_rs_only(sp, dt, rules_cfg, today, now)
        return
    if mode in ("auto", "daily"):
        daily(sp, dt, settings, rules_cfg, state, today, report, history, snaps, charts, mr=mr, mr_charts=mr_charts)
    if mode == "charts" and str(state.get("last_charts", ""))[:10] == today and now.hour * 60 + now.minute >= 15 * 60 + 35 \
            and str(state.get("last_charts", ""))[11:16] >= "15:35":
        print("Charts already updated after the market closed today - nothing to do")   # backup timer, already done
        return
    if mode == "charts":   # 3:50 PM Mon-Fri (5 Dec 2026): today's candle in every chart, nothing else
        price_step(sp, dt, mr, settings, report, history, today, charts, mr_charts, moves=False)
    # Strategies (paper trading until a broker is connected)
    strat_cfg, book = strategy.load_settings(), storage.load_json("strategy_trades.json", {})
    mood, idx_hist = None, None
    if mode in ("auto", "daily") and charts and any(x.get("type") in strategy.TRADING_TYPES for x in strat_cfg.get("strategies", [])):
        try:
            idx_hist = market.history()
            mood = market.Mood(idx_hist)  # Nifty Smallcap 100 vs EMA 50 (Smart Switch + climax exit levels)
            if not mood.t:
                report["warnings"].append("Nifty Smallcap 100 prices not available — Smart Switch uses Swing exits and climax exits use the lower levels today")
        except Exception as e:
            report["warnings"].append(f"Nifty Smallcap 100 check failed: {e}")
    # Your own growth stock list (data/universe): prices when a strategy trades it, or when its backtest is due
    growth, g_stocks, g_charts, g_missing = None, None, {}, []
    trade_growth = any(x.get("on") and x.get("list") == "GROWTH" and x.get("type") in strategy.TRADING_TYPES
                       for x in strat_cfg.get("strategies", []))
    u_due, g_failed = False, False
    if mode in ("auto", "daily") and charts:
        try:
            u_due = universe.due(today)
            if trade_growth or u_due:
                g_stocks = universe.load_list()
                g_charts, g_missing = universe.get_charts(g_stocks, span="max" if u_due else "2y")
                growth = {s_: n_ for s_, n_, _, _ in g_stocks} if g_charts else None
                print(f"Growth list: prices for {len(g_charts)} of {len(g_stocks)} stocks")
                if trade_growth and len(g_charts) < len(g_stocks) * 0.5:
                    report["warnings"].append(f"Growth list: prices for only {len(g_charts)} of {len(g_stocks)} stocks today")
        except Exception as e:
            g_failed = True   # do not download everything again for the backtest today
            report["warnings"].append(f"Growth list prices failed: {e}")
    if mode in ("auto", "daily") and charts:
        try:
            try:   # sunrise sector score: tie-break of the buy order (1 Dec 2026)
                import sunrise
                strategy.SUNRISE = {k: v["score"] for k, v in sunrise.view(sp, dt, snaps)["stocks"].items() if v.get("rank")}
            except Exception:
                strategy.SUNRISE = {}
            # Overall Rank Score (2 Dec 2026): ranks SP / DT top to bottom and decides which buy signal is taken first
            import overall
            cat_notes = storage.load_json("catalysts.json", {})
            ov_rs3 = overall.rs3_all(sp, dt, charts)
            try:
                ov = overall.build(sp, dt, snaps, cat_notes, ov_rs3, strategy.SUNRISE, full=float(rules_cfg.get("full_marks", 13)))
                strategy.OVERALL = {k: v["score"] for k, v in ov.items()}
            except Exception as e:
                strategy.OVERALL = {}
                report["warnings"].append(f"Overall rank failed: {e}")
            # RS Smart Switch (28 Dec 2026): stocks of the RS scanner list, prices from the saved BSE day files
            rs_names, rs_charts = None, {}
            if any(x.get("list") == "RS" and x.get("type") in strategy.TRADING_TYPES for x in strat_cfg.get("strategies", [])):
                try:
                    import rs_scan
                    rs_names = {x["code"]: {"name": x["name"], "p12": x.get("p12"), "p52": x.get("p52")}
                                for x in (storage.load_json("rs_scan.json", {}) or {}).get("stocks") or []}
                    rs_ids = {x.get("id") for x in strat_cfg.get("strategies", []) if x.get("list") == "RS"}
                    held = {t_["symbol"] for t_ in book.get("open", []) if t_.get("strategy") in rs_ids}
                    rs_charts = rs_scan.charts_for(set(rs_names) | held)
                except Exception as e:
                    report["warnings"].append(f"RS Smart Switch prices failed: {e}")
            report["strategy"] = strategy.run(strat_cfg, book, {**g_charts, **rs_charts, **charts}, sp, dt, today=today, mood=mood,
                                              growth=growth, rs=rs_names)
            try:   # again with the "buy tomorrow" stocks (full chart-setup points), saved for the dashboard
                ready = {x["symbol"] for lst in (book.get("setups") or {}).values() for x in (lst or [])}
                ov = overall.build(sp, dt, snaps, cat_notes, ov_rs3, strategy.SUNRISE, ready, full=float(rules_cfg.get("full_marks", 13)))
                storage.save_json("overall_rank.json", {"as_of": today, "weights": overall.W, "stocks": ov})
                try:   # does the rank work? top 20 vs bottom 20 vs all SP vs Smallcap 100, month by month
                    import rank_check
                    rc_data, rc_closed = rank_check.update(sp, dt, {"stocks": ov}, idx_hist, today)
                    if rc_closed:
                        tg.send(os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID"),
                                rank_check.message(rc_closed, rc_data["summary"]))
                except Exception as e:
                    report["warnings"].append(f"Rank check failed: {e}")
            except Exception as e:
                report["warnings"].append(f"Overall rank failed: {e}")
            report["strategy"]["health"] = strategy.edge(book.get("closed"))
            storage.save_json("strategy_trades.json", book)
            storage.append_trade_log(report["strategy"].get("log"))
        except Exception as e:  # never stop the watchlist for a strategy problem
            report["warnings"].append(f"Strategy check failed: {e}")
        # Backtest: the same rules on all past candles of the stocks each strategy scans
        try:
            names = {k: (sp.get(k) or dt.get(k) or {}).get("name") or k for k in charts}
            bt = {}
            for st_ in strat_cfg.get("strategies", []):
                if st_.get("type") not in strategy.TRADING_TYPES:
                    continue
                lst = st_.get("list", "SP")
                if lst in ("GROWTH", "RS"):
                    continue  # tested in the stock-list backtest below / the RS study (data/rs_study.json)
                syms = sorted(sp) if lst == "SP" else sorted(dt) if lst == "DT" else sorted(set(sp) | set(dt))
                strategy.set_tf(st_)   # Weekly Investment (8 Dec 2026): weekly candles of the same stocks
                tune_keep = strategy.apply_tune(st_)   # feedback-loop settings (12 Dec 2026)
                strategy.SIZE_FN = strategy.size_fn_of(st_, mood)   # market-based size (14 Dec 2026)
                charts_d, charts = charts, strategy.charts_for(st_, {s_: charts[s_] for s_ in syms if s_ in charts} if strategy.is_weekly(st_) else charts, today)
                try:
                    trades = strategy.backtest(st_, charts, names, syms, mood=mood)
                    # only the last 2 years are shown: split into the 2nd last year and the last year
                    d2 = (now - timedelta(days=730)).strftime("%Y-%m-%d")
                    d1 = (now - timedelta(days=365)).strftime("%Y-%m-%d")
                    cap, pct = float(st_.get("capital", strategy.DEF_CAPITAL)), float(st_.get("pct", strategy.DEF_PCT))
                    recent = [t for t in trades if t["entry_date"] >= d2]
                    rep = strategy.report(recent)
                    closed = [t for t in recent if t["status"] == "closed"]
                    if len(closed) > 1:  # honest view: result without the single best trade
                        best = max(closed, key=lambda t: t["pnl"])
                        rep["without_best"] = round(rep["total_pnl"] - best["pnl"], 2)
                        rep["best_trade"] = f"{best['name']} {best['entry_date']}"
                    keep = sorted(recent, key=lambda t: t["entry_date"], reverse=True)[:300]
                    # entry rule comparison (18 Nov 2026), last 2 years with one money pot
                    cmp_ = {}
                    for v in strategy.ENTRY_VARIANTS:
                        tv = trades if v == "new" else strategy.backtest_variant(v, st_, charts, names, syms, mood=mood)
                        pv = strategy.portfolio(tv, d2, capital=cap, pct=pct, rank=st_.get("rank"))
                        cmp_[v] = {k: pv[k] for k in ("return_pct", "trades", "win_rate", "max_drawdown_pct", "skipped")}
                    # pyramiding test (19 Nov 2026, backtest only): add on a new breakout while the first trade is in profit
                    # (Add 1 is live since 19 Nov 2026, so "trades" already include add-ons; "none" = without them)
                    tp = strategy.backtest_pyramid(st_, charts, names, syms, mood=mood, max_adds=0)
                    pyr = {"none": strategy.pyramid_summary(tp, d2, capital=cap, pct=pct, rank=st_.get("rank")),
                           "add1": strategy.pyramid_summary(trades, d2, capital=cap, pct=pct, rank=st_.get("rank"))}
                    # old-high exit test (3 Dec 2026, backtest only): rules A + B + C when the buy is below an old high
                    oh_trades = strategy.backtest_with({"OLD_HIGH_EXIT": True}, st_, charts, names, syms, mood=mood)
                    oh_test = {}
                    for v, tv in (("current", trades), ("old_high_abc", oh_trades)):
                        pv = strategy.portfolio(tv, d2, capital=cap, pct=pct, rank=st_.get("rank"))
                        oh_test[v] = {k: pv[k] for k in ("return_pct", "trades", "win_rate", "max_drawdown_pct", "skipped")}
                    oh_test["below_old_high"] = sum(1 for t in oh_trades if t.get("entry_date", "") >= d2 and (t.get("old_high") or t.get("oh_broken")))
                    bt[st_["id"]] = {"entry_test": cmp_, "pyramid_test": pyr, "oldhigh_test": oh_test, "report": rep, "trades": [{k: t.get(k) for k in ("symbol", "name", "entry_date", "entry", "qty",
                                     "status", "pnl", "pnl_pct", "hold_days", "closed_on", "exits", "open_pnl", "type", "regime")} for t in keep],
                                     "as_of": today, "stocks": len(syms),
                                     "last2y": strategy.portfolio(trades, d2, capital=cap, pct=pct, rank=st_.get("rank")),
                                     "year2": strategy.portfolio(trades, d2, d1, capital=cap, pct=pct, rank=st_.get("rank")),
                                     "year1": strategy.portfolio(trades, d1, capital=cap, pct=pct, rank=st_.get("rank")),
                                     "index_from": mood.t[0] if mood and mood.t else None,
                                     # 10 years, calendar year by year (a fresh ₹10 lakh each year) - for bull / bear comparison
                                     "by_year": {str(y): {k: v for k, v in strategy.portfolio(trades, f"{y}-01-01", f"{y + 1}-01-01",
                                                 capital=cap, pct=pct, rank=st_.get("rank")).items() if k in ("return_pct", "trades", "win_rate", "max_drawdown_pct",
                                                 "open_trades", "final")} for y in range(now.year - 9, now.year + 1)},
                                     "stocks_with_history": {str(y): sum(1 for s_ in syms if charts.get(s_) and charts[s_]["t"]
                                                             and charts[s_]["t"][0] <= f"{y - 1}-02-01") for y in range(now.year - 9, now.year + 1)}}
                finally:
                    charts = charts_d
                    strategy.set_tf(None)
                    strategy.restore_tune(tune_keep)
                    strategy.SIZE_FN = None
            bt["_market"] = market_years(mood, now.year)
            storage.save_json("strategy_backtest.json", bt)
        except Exception as e:
            report["warnings"].append(f"Strategy backtest failed: {e}")
        # Backtest on your own stock list in data/universe/ (when it changed, or weekly)
        try:
            if u_due and g_stocks and len(g_charts) < 0.7 * len(g_stocks):
                report["warnings"].append(f"Stock-list backtest postponed: prices for only {len(g_charts)} of {len(g_stocks)} stocks today")
            elif u_due and not g_failed:
                u = universe.run(strat_cfg, mood, today, now.year, stocks=g_stocks, charts=g_charts or None, missing=g_missing)
                if u:
                    print(f"Stock-list backtest: {u['with_prices']} of {u['stocks']} stocks with prices")
        except Exception as e:
            report["warnings"].append(f"Stock-list backtest failed: {e}")
        # Fairer test of Smart Switch before real money (24 Nov 2026): weekly, on the day full stock-list prices are downloaded
        try:
            if robust.due(today) and u_due and not g_failed and g_charts:
                names_ = {k: (sp.get(k) or dt.get(k) or {}).get("name") or k for k in charts}
                g_names = {s_: n_ for s_, n_, _, _ in (g_stocks or [])}
                robust.run(strat_cfg, charts, names_, sorted(s_ for s_ in sp if s_ in charts), g_charts, g_names, mood, today, now.year)
                print("Robust test of Smart Switch saved")
        except Exception as e:
            report["warnings"].append(f"Robust strategy test failed: {e}")
    # Paper-trading report card (every run, shown in the Strategy tab): live vs backtest + verdict
    rc_cards = None
    try:
        import report_card
        rc_cards = report_card.build(strat_cfg, book, storage.load_json("strategy_backtest.json", {}),
                                     storage.load_json("universe_backtest.json", {}), idx_hist or market.cached(), today)["cards"]
    except Exception as e:
        report["warnings"].append(f"Report card failed: {e}")
    # Financial-year record of every strategy (8 Dec 2026): kept for ever, a finished year is frozen
    try:
        import fy_record
        fy_record.build(strat_cfg, book, idx_hist or market.cached(), today)
    except Exception as e:
        report["warnings"].append(f"Financial-year record failed: {e}")
    # Monthly paper-trading check (first run of each month): live result vs what the backtest expected
    if mode in ("auto", "daily") and str(state.get("last_strategy_check", ""))[:7] != today[:7]:
        try:
            lines = strategy_check(strat_cfg, book, storage.load_json("strategy_backtest.json", {}),
                                   storage.load_json("universe_backtest.json", {}), today)
            if rc_cards:   # report-card verdicts (3 Dec 2026)
                icon = {"ready": "🟢", "keep": "🟡", "early": "🟡", "bad": "🔴"}
                lines = (lines or []) + [f"{icon.get(c['verdict'], '🟡')} {html.escape(c['name'])}: {html.escape(c['why'])}" for c in rc_cards]
            if lines:
                report["strategy_check"] = lines
            state["last_strategy_check"] = today
        except Exception as e:
            report["warnings"].append(f"Monthly strategy check failed: {e}")
    # One-time check of all SP / DT stocks with the new Business / Management / Future marks (extra_marks: preview)
    if mode in ("auto", "daily"):
        try:
            marks_preview(sp, dt, rules_cfg, state, today, report)
        except Exception as e:
            report["warnings"].append(f"New marks preview failed: {e}")
        try:
            rs_preview(sp, dt, rules_cfg, state, today, report, charts)
        except Exception as e:
            report["warnings"].append(f"RS preview failed: {e}")
    # Runs on the review day, or on the next run if that day was missed (crash, skipped run)
    is_review_day = now.day >= int(settings.get("monthly_review_day", 1)) and str(state.get("last_monthly", ""))[:7] != today[:7]
    if not state.get("last_monthly"):
        state["last_monthly"] = today  # first run ever: the first review is on the next review day
        is_review_day = False
    if mode == "monthly" or (mode == "auto" and is_review_day):
        monthly(sp, dt, rules_cfg, today, report, history, snaps, charts=charts, mr=mr)
        if storage.screener_blocked():   # Screener blocked us (or out of time): the review runs again tomorrow
            report["warnings"].append("Screener blocked the monthly review part-way — it will run again on the next run")
        else:
            state["last_monthly"] = today

    for sym in [s for s in mr if s in sp or s in dt]:   # came back another way (e.g. a new email): not in MR any more
        mr.pop(sym)
    storage.save_list("SP", sp)
    storage.save_list("MR", mr)
    storage.save_list("DT", dt)
    # RS scanner (24 Dec 2026): smallcaps beating the Smallcap 100 over 12 and 52 weeks, above the 200 EMA
    if mode != "charts" and not storage.out_of_time():
        try:
            import rs_scan
            rsr = rs_scan.run(today)
            if rsr.get("error"):
                report["warnings"].append(f"RS scanner: {rsr['error']}")
        except Exception as e:   # never stop the run for this
            report["warnings"].append(f"RS scanner failed: {e}")
    listed = set(sp) | set(dt) | set(mr)      # MR kept too (18 Dec 2026: management numbers of MR stocks)
    snaps = {k: v for k, v in snaps.items() if k in listed}
    storage.save_json("fundamentals.json", snaps)
    # Management score v2 (18 Dec 2026): fixed checklist from robot numbers + Claude's facts, refresh queue for the
    # "Management notes" task, and the monthly "does the management score work?" check
    if True:   # every run incl. the 3:40 PM charts run, so the queue is fresh for the 9:13 PM Management notes run
        try:
            import mgmt_score
            import mgmt_check
            notes = storage.load_json("management.json", {}) or {}
            ms_scores, ms_queue = mgmt_score.build((("SP", sp), ("DT", dt), ("MR", mr)), snaps, notes, today)
            storage.save_json("mgmt_scores.json", {"as_of": today, "scores": ms_scores})
            storage.save_json("mgmt_queue.json", {"as_of": today, "count": len(ms_queue), "queue": ms_queue})
            mgmt_check.update((sp, dt, mr), ms_scores, today)
        except Exception as e:   # never stop the run for this
            report["warnings"].append(f"Management score failed: {e}")
        # Business quality score (18 Dec 2026): same idea - fixed checklist, refresh queue for "Business notes", monthly check
        try:
            import biz_score
            import mgmt_check
            import sunrise
            bnotes = storage.load_json("business.json", {}) or {}
            sv = sunrise.view(sp, {**dt, **mr}, snaps)
            bz_scores, bz_queue = biz_score.build((("SP", sp), ("DT", dt), ("MR", mr)), snaps, bnotes, today, sv)
            storage.save_json("biz_scores.json", {"as_of": today, "scores": bz_scores})
            storage.save_json("biz_queue.json", {"as_of": today, "count": len(bz_queue), "queue": bz_queue})
            mgmt_check.update((sp, dt, mr), bz_scores, today, file="biz_check.json", parts=biz_score.PARTS)
        except Exception as e:   # never stop the run for this
            report["warnings"].append(f"Business score failed: {e}")
        # Catalyst score + forecast scorecard (18 Dec 2026): forecasts saved before results and checked after,
        # fixed-checklist catalyst score, refresh queue for the Catalyst task, monthly check
        try:
            import cat_score
            import mgmt_check
            cats = storage.load_json("catalysts.json", {}) or {}
            ct_scores, ct_queue, ct_acc = cat_score.build((("SP", sp), ("DT", dt), ("MR", mr)), snaps, cats, today)
            storage.save_json("cat_scores.json", {"as_of": today, "accuracy": ct_acc, "scores": ct_scores})
            storage.save_json("cat_queue.json", {"as_of": today, "count": len(ct_queue), "queue": ct_queue})
            mgmt_check.update((sp, dt, mr), ct_scores, today, file="cat_check.json", parts=cat_score.PARTS)
        except Exception as e:   # never stop the run for this
            report["warnings"].append(f"Catalyst score failed: {e}")
    storage.log(history)
    if mode == "charts":
        state["last_charts"] = now.isoformat(timespec="minutes")
    else:
        state["last_run"] = now.isoformat(timespec="minutes")
    if fx.logged_in() and fx.LOGIN_SEEN["pages"]:      # Tasks tab: is the Screener login key still working?
        state["screener_login"] = {"checked": today, "ok": fx.LOGIN_SEEN["ok"] > 0,
                                   "pages": fx.LOGIN_SEEN["pages"], "logged": fx.LOGIN_SEEN["ok"]}
    elif not fx.logged_in():
        state["screener_login"] = {"checked": today, "ok": False, "missing": True}
    storage.save_state(state)
    summary = {k: report.get(k) for k in ("added", "rejected", "to_dt", "to_sp", "removed", "unchecked", "investor_moves",
                                          "no_price", "warnings", "first_marked", "new_listing", "per_alert", "email_total",
                                          "already_listed", "price_date", "monthly_pass")}
    summary.update(mode=mode, monthly_done=bool(report.get("monthly_done")),
                   run_at=now.strftime("%d %b %Y, %I:%M %p IST"))
    if mode == "charts":   # keep the morning run's report; only the price date and chart time change
        summary = {**storage.load_json("last_run.json", {}), "price_date": report.get("price_date") or "",
                   "charts_at": now.strftime("%d %b %Y, %I:%M %p IST")}
    storage.save_json("last_run.json", summary)
    alert_store = storage.load_json("alerts.json", {})
    alert_store["as_of"] = summary.get("run_at", "")
    rules_cfg = {**rules_cfg, "_repo": os.getenv("GITHUB_REPOSITORY", "")}
    # the lists and data above are already saved: a problem in the page or the message must not lose them
    try:
        try:
            sec = sectors.build(sp, dt, snaps, charts, idx_hist or market.cached(), override=storage.load_json(sectors.OVERRIDE_FILE, {}))
        except Exception as e:   # the rest of the page is still built
            sec = None
            report["warnings"].append(f"Sector Rotation not updated: {e}")
        web.build(sp, dt, summary, storage.load_history(), rules_cfg, snaps=snaps, charts={**mr_charts, **charts} or None, alerts=alert_store, sectors=sec,
                  strategies={"settings": strat_cfg, "book": book, "backtest": storage.load_json("strategy_backtest.json", {}),
                              "universe": storage.load_json("universe_backtest.json", None),
                              "log": storage.load_trade_log()})
    except Exception as e:
        print("Dashboard build failed:", e)
        report["warnings"].append(f"Dashboard could not be updated today: {e}")
    if mode == "charts":
        print(f"Charts updated: prices of {report.get('price_date')} for SP {len(sp)}, DT {len(dt)}, MR {len(mr)}")
        return
    try:
        msg = build_message(report, sp, dt, now.strftime("%d %b %Y"), str(settings.get("dashboard_url") or "").strip())
    except Exception as e:
        msg = f"📊 TechnoFunda Watchlist — {now.strftime('%d %b %Y')}\nThe daily message could not be built ({html.escape(str(e))}). Lists are saved; see the dashboard."
    tg.send(os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID"), msg)


if __name__ == "__main__":
    main()
