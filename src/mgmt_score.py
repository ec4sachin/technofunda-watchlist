"""Management score v2 (18 Dec 2026, Sacheen): a FIXED points checklist, so the same facts always give the same score.

Score out of 10 = Capability 0-2 + Capital allocation 0-2 + Walk the talk 0-2 + Integrity & governance 0-3 + Accounting 0-1.
Two kinds of input:
  * numbers the robot reads itself from Screener (data/fundamentals.json, keys mg_* and the usual ratios);
  * facts the daily "Management notes" task collects from filings and concalls (data/management.json -> "facts").
Each rule that fires is kept as a reason ("+0.5 ROCE 24%" / "-1 pledge 9%"), shown on the website.
Notes written before v2 have no "facts": their old walk / integrity points are used (scaled) and marked provisional."""

PARTS = (("capability", "Capability", 2), ("capital", "Capital allocation", 2), ("walk", "Walk the talk", 2),
         ("integrity", "Integrity & governance", 3), ("accounts", "Accounting quality", 1))
STALE_DAYS = 120


def _num(x):
    try:
        return None if x is None or x == "" else float(x)
    except (TypeError, ValueError):
        return None


def _clamp(v, hi):
    return max(0.0, min(float(hi), round(v * 2) / 2))


def _g(d, k):
    return _num((d or {}).get(k))


def capability(f):
    """Growth + returns, robot numbers only."""
    why, pts = [], 0.0
    pg = _g(f, "profit_growth_5y")
    lab = "5y"
    if pg is None:
        pg, lab = _g(f, "profit_growth_3y"), "3y"
    sg = _g(f, "sales_growth_5y") if lab == "5y" else _g(f, "sales_growth_3y")
    if pg is not None:
        if pg >= 20 and (sg is None or sg >= 12):
            pts += 1
            why.append(f"+1 profit growth {pg:g}%/yr ({lab})")
        elif pg >= 10:
            pts += 0.5
            why.append(f"+0.5 profit growth {pg:g}%/yr ({lab})")
        else:
            why.append(f"0 profit growth {pg:g}%/yr ({lab})")
    roce = _g(f, "roce")
    if roce is not None:
        if roce >= 20:
            pts += 1
            why.append(f"+1 ROCE {roce:g}%")
        elif roce >= 12:
            pts += 0.5
            why.append(f"+0.5 ROCE {roce:g}%")
        else:
            why.append(f"0 ROCE {roce:g}%")
        old = _g(f, "mg_roce_3y_ago")
        if old is not None and roce < old - 8 and pts > 0:
            pts -= 0.5
            why.append(f"-0.5 ROCE falling ({old:g}% 3 years ago)")
    return _clamp(pts, 2), why


def capital(f, x):
    """How well new money is used: return on new capital, stuck projects, dividends, acquisitions, dilution."""
    why, pts = [], 0.0
    inc, roce = _g(f, "mg_inc_roce"), _g(f, "roce")
    if not f.get("mg_v"):
        pts = 1.0
        why.append("1: robot numbers not read yet (neutral) - provisional")
    elif inc is not None:
        if inc >= 20:
            pts += 1
            why.append(f"+1 return on new capital {inc:g}% (3y)")
        elif inc >= 10:
            pts += 0.5
            why.append(f"+0.5 return on new capital {inc:g}% (3y)")
        else:
            why.append(f"0 return on new capital {inc:g}% (3y)")
    elif roce is not None and roce >= 15 and f.get("mg_v"):
        pts += 0.5
        why.append("+0.5 grew without much new capital")
    pay = _g(f, "mg_payout_3y")
    if pay is not None and pay >= 10:
        pts += 0.5
        why.append(f"+0.5 dividend payout {pay:g}% (3y avg)")
    if _num(x.get("dilution_count_3y")) == 0 and inc is not None and inc >= 15:
        pts += 0.5
        why.append("+0.5 growth paid from own cash (no new shares in 3 years)")
    if (x.get("acq_record") or "") == "good":
        pts += 0.5
        why.append("+0.5 acquisitions worked")
    cw, cy = _g(f, "mg_cwip_pct"), _g(f, "mg_cwip_years")
    if cy is not None and cy >= 3 and (cw or 0) > 25:
        pts -= 0.5
        why.append(f"-0.5 capital work in progress {cw:g}% for 3 years (project not finishing)")
    if (x.get("acq_record") or "") == "bad":
        pts -= 0.5
        why.append("-0.5 acquisitions destroyed value")
    if x.get("unrelated_diversify"):
        pts -= 0.5
        why.append("-0.5 money put into unrelated business")
    dil = _num(x.get("dilution_count_3y"))
    if dil is not None and dil >= 2 and (inc is None or inc < 15):
        pts -= 0.5
        why.append(f"-0.5 {dil:g} share issues in 3 years with low return on new capital")
    return _clamp(pts, 2), why


def walk(x, old=None):
    """Promise hit rate over 2-3 years: kept = 1, partly = 0.5."""
    r = x.get("walk_record") or {}
    k, p, m = (_num(r.get(n)) or 0 for n in ("kept", "partly", "missed"))
    n = k + p + m
    if n >= 2:
        hit = (k + 0.5 * p) / n
        pts = 2 if hit >= 0.8 else 1.5 if hit >= 0.6 else 1 if hit >= 0.4 else 0.5 if hit >= 0.2 else 0
        return float(pts), [f"{pts:g}: kept {k:g}, partly {p:g}, missed {m:g} of {n:g} promises ({hit * 100:.0f}%)"]
    if n == 1:
        pts = 1.5 if k else 1 if p else 0.5
        return pts, [f"{pts:g}: only one checkable promise ({'kept' if k else 'partly' if p else 'missed'})"]
    if x:
        pts = 0.5 if (x.get("concalls") or "") == "none" else 1
        return pts, [f"{pts:g}: no number guidance to check" + (" and no concalls" if pts == 0.5 else "")]
    if old is not None:
        pts = _clamp(old * 2 / 3, 2)
        return pts, [f"{pts:g}: from the older note (walk {old:g}/3) - provisional"]
    return None, []


def integrity(f, x, old=None):
    """Starts at 3; red flags take points away, skin-in-the-game signs give a little back (never above 3)."""
    if not x:
        if old is None:
            return None, []
        pts = _clamp(old * 0.75, 3)
        return pts, [f"{pts:g}: from the older note (integrity {old:g}/4) - provisional"]
    why, pts = [], 3.0

    def minus(v, txt):
        nonlocal pts
        pts -= v
        why.append(f"-{v:g} {txt}")

    pl = _num(x.get("pledge_pct"))
    if pl is not None and pl > 5:
        minus(1, f"promoter pledge {pl:g}%")
    elif pl is not None and pl > 0:
        minus(0.5, f"promoter pledge {pl:g}%")
    if x.get("pledge_rising"):
        minus(0.5, "pledge rising")
    sold = _num(x.get("promoter_sold_pct"))     # actual selling (a fall from a QIP / dilution is not selling)
    rob = _g(f, "promoter_change_1y")
    if sold is None and rob is not None and rob <= -2:
        sold = -rob                              # no fact collected: the robot's holding fall is used
    if sold is not None and sold >= 5:
        minus(1, f"promoters sold {sold:g}% in a year")
    elif sold is not None and sold >= 2:
        minus(0.5, f"promoters sold {sold:g}% in a year")
    if x.get("cheap_warrants"):
        minus(0.5, "cheap warrants / preferential shares to promoters")
    dil = _num(x.get("dilution_count_3y"))
    if dil is not None and dil >= 2:
        minus(0.5, f"{dil:g} equity issues in 3 years")
    rpt = _num(x.get("rpt_pct_sales"))
    if rpt is not None and rpt >= 25:
        minus(1, f"related-party deals {rpt:g}% of sales")
    elif rpt is not None and rpt >= 10:
        minus(0.5, f"related-party deals {rpt:g}% of sales")
    if x.get("promoter_loans"):
        minus(0.5, "loans / advances to promoter group firms")
    pay = _num(x.get("pay_pct_profit"))
    if pay is not None and pay >= 15:
        minus(1, f"promoter / director pay {pay:g}% of profit")
    elif pay is not None and pay >= 8:
        minus(0.5, f"promoter / director pay {pay:g}% of profit")
    kmp = _num(x.get("kmp_exits_2y"))
    if kmp is not None and kmp >= 2:
        minus(0.5, f"{kmp:g} CFO / CS / auditor / independent director exits in 2 years")
    reg = [r for r in (x.get("regulatory") or []) if r]
    if reg:
        minus(min(2, len(reg)), "regulatory / legal action: " + "; ".join(reg[:2]))
    bad = [r for r in (x.get("past_bad_cos") or []) if r]
    if bad:
        minus(min(2, len(bad)), "promoter's past companies failed: " + "; ".join(bad[:2]))
    if (x.get("rating_trend") or "") == "down":
        minus(0.5, "credit rating cut")
    if x.get("ipo_money_ok") is False:
        minus(0.5, "IPO / issue money not used as promised")
    if (x.get("team") or "") == "one-man" and not x.get("succession"):
        minus(0.5, "one-man show, no successor")
    if x.get("indep_board") is False:
        minus(0.5, "board not independent enough")
    if (x.get("concalls") or "") == "none":
        minus(0.5, "no concalls / presentations (low transparency)")
    if x.get("segment_data") is False:
        minus(0.5, "no segment break-up (low transparency)")
    plus = 0.0
    if x.get("promoter_bought"):
        plus += 0.5
        why.append("+0.5 promoters bought shares from the market")
    ph, p3 = _g(f, "promoter_holding"), _g(f, "mg_prom_change_3y")
    if ph is not None and ph >= 50 and (p3 is None or p3 >= -1):
        plus += 0.5
        why.append(f"+0.5 promoter stake {ph:g}% and steady")
    if (x.get("team") or "") == "professional" and x.get("succession"):
        plus += 0.5
        why.append("+0.5 professional team with succession")
    pts += min(plus, 1)
    if not why:
        why.append("3: no red flags found")
    return _clamp(pts, 3), why


def accounts(f, x):
    """Starts at 1: cash conversion, other income, contingent liabilities, receivables, auditor."""
    why, pts = [], 1.0
    cfo = _g(f, "cfo_to_profit_5y")
    if cfo is not None and cfo < 0:
        pts -= 1
        why.append(f"-1 operating cash flow negative (CFO/profit {cfo:g}, 5y)")
    elif cfo is not None and cfo < 0.7:
        pts -= 0.5
        why.append(f"-0.5 weak cash conversion (CFO/profit {cfo:g}, 5y)")
    oi = _g(f, "mg_other_inc_pct")
    if oi is not None and oi > 25:
        pts -= 0.5
        why.append(f"-0.5 other income {oi:g}% of profit before tax")
    ct = _g(f, "cash_tax_3y")    # 24 Dec 2026: cash tax paid vs tax in the P&L, 3 years (ideal 0.8-1.2)
    if ct is not None and ct < 0.6:
        pts -= 0.5
        why.append(f"-0.5 cash tax paid only {ct * 100:.0f}% of the tax in the P&L (3y) - profit may be overstated")
    cl, nw = _num((x or {}).get("contingent_cr")), _g(f, "mg_networth")
    if cl is not None and nw and nw > 0 and cl / nw > 0.25:
        pts -= 0.5
        why.append(f"-0.5 contingent liabilities ₹{cl:g} cr = {cl / nw * 100:.0f}% of net worth")
    dd, dd0 = _g(f, "debtor_days"), _g(f, "mg_debtor_days_3y_ago")
    if dd is not None and dd0 is not None and dd > 90 and dd - dd0 > 30:
        pts -= 0.5
        why.append(f"-0.5 debtor days up {dd0:g}→{dd:g}")
    iv, iv0 = _g(f, "mg_inv_days"), _g(f, "mg_inv_days_3y_ago")
    if iv is not None and iv0 is not None and iv > 120 and iv - iv0 > 45:
        pts -= 0.5
        why.append(f"-0.5 inventory days up {iv0:g}→{iv:g}")
    if (x or {}).get("auditor_issue"):
        pts -= 1
        why.append("-1 auditor qualification / auditor resigned")
    if not why:
        why.append("1: clean (cash conversion and other checks fine)")
    return _clamp(pts, 1), why


def score(f, note):
    """{total, parts{k: pts}, why{k: [..]}, provisional, missing[..]} for one stock.
    f = Screener snapshot (may be {}), note = management.json entry (may be None)."""
    f = f or {}
    note = note or {}
    x = note.get("facts") or {}
    oldp = note.get("parts") if not x else {}
    oldp = oldp or {}
    res = {"parts": {}, "why": {}}
    res["parts"]["capability"], res["why"]["capability"] = capability(f)
    res["parts"]["capital"], res["why"]["capital"] = capital(f, x)
    res["parts"]["walk"], res["why"]["walk"] = walk(x, _num(oldp.get("walk")))
    res["parts"]["integrity"], res["why"]["integrity"] = integrity(f, x, _num(oldp.get("integrity")))
    res["parts"]["accounts"], res["why"]["accounts"] = accounts(f, x)
    missing = [k for k, v in res["parts"].items() if v is None]
    if missing:
        res["total"] = None
    else:
        res["total"] = _clamp(sum(res["parts"].values()), 10)
    res["provisional"] = bool(note) and not x
    res["robot"] = bool(f.get("mg_v"))
    return res


def stale(note, snap, today):
    """Why a note needs a fresh look (None = fresh). Order = priority."""
    from datetime import datetime
    if not note:
        return "no note"
    if not note.get("facts"):
        return "old format (v1)"
    q = ((snap or {}).get("quarters") or {}).get("t") or []
    if q and note.get("results_upto") and q[-1] != note["results_upto"]:
        return f"new results ({q[-1]})"
    try:
        days = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(note.get("date", "2000-01-01"), "%Y-%m-%d")).days
    except ValueError:
        days = 999
    if days > STALE_DAYS:
        return f"older than {STALE_DAYS} days"
    return None


def build(lists, snaps, notes, today):
    """Scores for every stock in the lists + the refresh queue for the Management notes task."""
    out, queue = {}, []
    order = {"no note": 0, "old format (v1)": 2, "new results": 1, "older than": 3}
    for list_name, items in lists:
        for sym, row in items.items():
            note = notes.get(sym)
            sc = score(snaps.get(sym), note)
            why = stale(note, snaps.get(sym), today)
            sc["stale"] = why
            out[sym] = sc
            if why:
                pr = next((v for k, v in order.items() if why.startswith(k)), 9)
                queue.append({"symbol": sym, "name": row.get("name", ""), "list": list_name, "why": why, "p": pr,
                              "consolidated": row.get("consolidated", "yes") != "no"})
    queue.sort(key=lambda q: (q["p"], q["list"] != "SP", q["symbol"]))
    for q in queue:
        q.pop("p")
    return out, queue
