"""Business quality score (18 Dec 2026, Sacheen): a FIXED points checklist, like the management score.

Score out of 10 = Moat 0-3 + Growth runway 0-2 + Revenue quality 0-2 + Pricing power & business model 0-2 + Risks 0-1.
Inputs:
  * robot numbers from Screener (data/fundamentals.json: bz_* and the usual ratios);
  * the sunrise score of the stock's sub-sector (data/sunrise_sectors.json via sunrise.view);
  * facts the daily "Business notes" task collects from annual reports / presentations (data/business.json -> "facts").
Sunrise exposure: the sector score counts only for the share of revenue that really is in that sunrise business."""
from mgmt_score import _clamp, _g, _num

PARTS = (("moat", "Moat", 3), ("runway", "Growth runway", 2), ("revenue", "Revenue quality", 2),
         ("pricing", "Pricing power & model", 2), ("risks", "Risks", 1))
STALE_DAYS = 180
BARRIERS = {"approvals": "approvals / licences", "technology": "technology / IP", "brand": "brand",
            "distribution": "distribution network", "switching": "customer switching cost", "scale": "scale / cost leader",
            "network": "network effect", "patents": "patents", "raw_material": "raw material access", "location": "location"}


def exposure(sun, x):
    """Effective sunrise score = sector score x share of revenue in that sunrise business."""
    if sun is None:
        return None, None
    pct = _num((x or {}).get("sunrise_pct"))
    if pct is None:
        return None, None
    return round(sun * max(0.0, min(pct, 100.0)) / 100, 1), pct


def moat(f, x):
    why, pts = [], 0.0
    bars = [b for b in (x.get("barriers") or []) if b]
    if bars:
        add = min(1.5, 0.5 * len(bars))
        pts += add
        why.append(f"+{add:g} entry barriers: " + ", ".join(BARRIERS.get(b, b) for b in bars[:4]))
    rank = _num(x.get("market_rank"))
    if rank is not None and rank <= 1:
        pts += 1
        why.append("+1 market leader (#1)")
    elif rank is not None and rank <= 3:
        pts += 0.5
        why.append(f"+0.5 market position #{rank:g}")
    roce, old = _g(f, "roce"), _g(f, "mg_roce_3y_ago")
    if roce is not None and roce >= 18 and (old is None or old >= 18):
        pts += 0.5
        why.append(f"+0.5 high returns kept up (ROCE {roce:g}%" + (f", {old:g}% 3 years ago)" if old is not None else ")"))
    if not why:
        why.append("0: no clear moat found")
    return _clamp(pts, 3), why


def runway(x, eff):
    why, pts = [], 0.0
    if eff is not None:
        if eff >= 6:
            pts += 1
            why.append(f"+1 sunrise exposure score {eff:g}/10")
        elif eff >= 3:
            pts += 0.5
            why.append(f"+0.5 sunrise exposure score {eff:g}/10")
        else:
            why.append(f"0 sunrise exposure score {eff:g}/10")
    mg = _num(x.get("market_growth_pct"))
    if mg is not None and mg >= 12:
        pts += 0.5
        why.append(f"+0.5 its market grows {mg:g}% a year")
    sh = _num(x.get("market_share_pct"))
    if sh is not None and sh <= 15:
        pts += 0.5
        why.append(f"+0.5 room to grow (market share {sh:g}%)")
    if x.get("new_capacity"):
        pts += 0.5
        why.append("+0.5 new capacity / products coming: " + str(x["new_capacity"])[:80])
    if [t for t in (x.get("tailwinds") or []) if t]:
        pts += 0.5
        why.append("+0.5 tailwind: " + "; ".join(x["tailwinds"][:2]))
    if not why:
        why.append("0: no runway facts")
    return _clamp(pts, 2), why


def revenue(x):
    why, pts = [], 1.0
    ob, rec = _num(x.get("order_book_years")), _num(x.get("recurring_pct"))
    if (ob is not None and ob >= 1.5) or (rec is not None and rec >= 40):
        pts += 0.5
        why.append("+0.5 revenue visibility (" + (f"order book {ob:g} years" if ob is not None and ob >= 1.5 else f"recurring {rec:g}%") + ")")
    t1, t5 = _num(x.get("top_customer_pct")), _num(x.get("top5_customers_pct"))
    if t5 is not None and t5 <= 25 and (t1 is None or t1 < 10):
        pts += 0.5
        why.append(f"+0.5 spread customer base (top 5 = {t5:g}%)")
    if t1 is not None and t1 >= 25:
        pts -= 0.5
        why.append(f"-0.5 one customer = {t1:g}% of sales")
    if t5 is not None and t5 >= 60:
        pts -= 0.5
        why.append(f"-0.5 top 5 customers = {t5:g}% of sales")
    seg = [s for s in (x.get("segments") or []) if isinstance(s, dict)]
    big = max((_num(s.get("pct")) or 0 for s in seg), default=None)
    if big is not None and big >= 90 and x.get("commodity_linked"):
        pts -= 0.5
        why.append("-0.5 one commodity-linked product is ~all revenue")
    gv = _num(x.get("govt_pct"))
    if gv is not None and gv >= 70:
        pts -= 0.5
        why.append(f"-0.5 government = {gv:g}% of sales (payment / policy risk)")
    if len(why) == 0:
        why.append("1: average (no visibility or concentration facts stand out)")
    return _clamp(pts, 2), why


def pricing(f, x):
    why, pts = [], 0.0
    sd, yrs = _g(f, "bz_opm_sd"), _g(f, "bz_opm_years")
    if sd is not None:
        if sd <= 3:
            pts += 1
            why.append(f"+1 steady margin (OPM moves ±{sd:g} pts over {yrs:g} years)")
        elif sd <= 6:
            pts += 0.5
            why.append(f"+0.5 fairly steady margin (±{sd:g} pts)")
        else:
            why.append(f"0 margin swings a lot (±{sd:g} pts) - cyclical")
    pr = _g(f, "bz_pricing")
    if pr is not None and pr >= -2:
        pts += 0.5
        why.append(f"+0.5 pricing power: margin held in the FY22-23 cost spike ({pr:+g} pts)")
    elif pr is not None:
        why.append(f"0 margin fell {pr:g} pts in the FY22-23 cost spike")
    dn, sy = _g(f, "bz_sales_down"), _g(f, "bz_sales_years")
    if dn is not None and sy and sy >= 5 and dn <= 1:
        pts += 0.5
        why.append(f"+0.5 sales fell in only {dn:g} of {sy:g} years")
    at = _g(f, "bz_asset_turn")
    if at is not None and at >= 2:
        pts += 0.5
        why.append(f"+0.5 asset-light (₹{at:g} sales per ₹1 of plant)")
    elif at is not None and at < 0.8:
        pts -= 0.5
        why.append(f"-0.5 asset-heavy (₹{at:g} sales per ₹1 of plant)")
    wc = _g(f, "working_capital_days")
    if wc is not None and wc >= 150:
        pts -= 0.5
        why.append(f"-0.5 heavy working capital ({wc:g} days)")
    if x.get("commodity_linked"):
        pts -= 0.5
        why.append("-0.5 prices follow a commodity")
    if not why:
        why.append("robot numbers not read yet")
    return _clamp(pts, 2), why


def risks(x):
    why, pts = [], 1.0
    for k, txt in (("rm_import_dependence", "depends on imported / China raw material"), ("disruption_risk", "technology could disrupt it"),
                   ("regulatory_risk", "big regulation / policy risk"), ("single_supplier", "depends on one supplier / licence"),
                   ("export_slowdown_risk", "export market slowdown hurts it")):
        if x.get(k):
            pts -= 0.5
            why.append(f"-0.5 {txt}")
    if not why:
        why.append("1: no big business risk found")
    return _clamp(pts, 1), why


def score(f, note, sun=None):
    f, note = f or {}, note or {}
    x = note.get("facts") or {}
    eff, pct = exposure(sun, x)
    res = {"parts": {}, "why": {}, "sunrise": sun, "exposure_pct": pct, "sunrise_eff": eff}
    if x:
        res["parts"]["moat"], res["why"]["moat"] = moat(f, x)
        res["parts"]["runway"], res["why"]["runway"] = runway(x, eff)
        res["parts"]["revenue"], res["why"]["revenue"] = revenue(x)
        res["parts"]["risks"], res["why"]["risks"] = risks(x)
    res["parts"]["pricing"], res["why"]["pricing"] = pricing(f, x)
    if not f.get("bz_opm_sd") and not f.get("bz_asset_turn") and (f.get("mg_v") or 0) < 2:
        res["parts"]["pricing"] = None
    res["total"] = _clamp(sum(res["parts"].values()), 10) if x and res["parts"]["pricing"] is not None else None
    return res


def stale(note, today):
    from datetime import datetime
    if not note or not note.get("facts"):
        return "no note"
    try:
        days = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(note.get("date", "2000-01-01"), "%Y-%m-%d")).days
    except ValueError:
        days = 999
    return f"older than {STALE_DAYS} days" if days > STALE_DAYS else None


def build(lists, snaps, notes, today, sun_view=None):
    """Scores for every listed stock + the refresh queue for the Business notes task."""
    stocks = (sun_view or {}).get("stocks") or {}
    out, queue = {}, []
    for list_name, items in lists:
        for sym, row in items.items():
            b = stocks.get(sym) or {}
            sun = _num(b.get("score")) if b.get("rank") else None
            note = notes.get(sym)
            sc = score(snaps.get(sym), note, sun)
            why = stale(note, today)
            sc["stale"] = why
            out[sym] = sc
            if why:
                queue.append({"symbol": sym, "name": row.get("name", ""), "list": list_name, "why": why,
                              "sector": b.get("sector", ""), "sub_sector": b.get("sub", ""), "sunrise_name": b.get("name", ""),
                              "sunrise_score": sun, "consolidated": row.get("consolidated", "yes") != "no"})
    queue.sort(key=lambda q: (q["why"] != "no note", q["list"] != "SP", q["symbol"]))
    return out, queue
