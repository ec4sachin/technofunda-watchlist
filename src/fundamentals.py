"""Steps 2 & 5 - read fundamentals from Screener.in and score them with your marks system (rules.yaml)."""
import math
import os
import re
import time

import requests
from bs4 import BeautifulSoup

import storage

BASE = "https://www.screener.in"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/128.0 Safari/537.36",
    "Accept-Language": "en-IN,en;q=0.9",
}
# Sacheen's own Screener login (1 Dec 2026): the "sessionid" cookie kept ONLY in the GitHub secret SCREENER_SESSIONID.
# With it the company page also shows the ratios he added to his Screener ratio list (e.g. Expected quarterly sales).
if os.environ.get("SCREENER_SESSIONID"):
    HEADERS["Cookie"] = "sessionid=" + os.environ["SCREENER_SESSIONID"].strip()


LOGIN_SEEN = {"pages": 0, "ok": 0}   # pages read this run / pages that showed the logged-in account (Tasks tab)


def logged_in():
    return "Cookie" in HEADERS


def login_check(code="TCS"):
    """Screener login key test (30 Dec 2026, mode "login"): prints only safe facts about the key (never the key itself)."""
    raw = os.environ.get("SCREENER_SESSIONID", "")
    v = raw.strip()
    print("key set:", bool(v), "| length:", len(v), "| has quotes:", '"' in v or "'" in v,
          "| starts with 'sessionid=':", v.lower().startswith("sessionid="), "| has spaces/newlines inside:", any(c.isspace() for c in v),
          "| only letters+digits:", v.isalnum())
    if v.lower().startswith("sessionid="):
        HEADERS["Cookie"] = "sessionid=" + v.split("=", 1)[1].strip().strip('"').strip("'")
    r = requests.get(BASE + f"/company/{code}/", headers=HEADERS, timeout=30)
    t = r.text
    print("status:", r.status_code, "| /logout on page:", "/logout" in t, "| login link on page:", "/login/" in t,
          "| expected-quarterly ratios:", any(k.startswith("exq_") for k in parse_company_page(t)),
          "| cookies Screener sent back:", sorted(r.cookies.keys()))
    a = requests.get(BASE + "/dash/", headers=HEADERS, timeout=30, allow_redirects=False)
    print("account page status:", a.status_code, "| redirect:", a.headers.get("Location", "")[:40])
    return "/logout" in t


def _expected(label):
    """Screener's expected quarterly ratios -> our key (None for other ratios). Screener's short names (seen 1 Dec 2026):
    Exp Qtr Sales, Exp Qtr Sales Var (%), Exp Qtr NP, Exp Qtr OP, Exp Qtr EPS (long names like "Expected quarterly
    net profit" are understood too)."""
    m = re.match(r"^(?:expected quarterly|expected qtr|exp\.? qtr|exp\.? quarterly)\s+(.*)$", label)
    if not m:
        return None
    rest = m.group(1).strip()
    if re.search(r"\b(var|variation|growth)\b", rest):
        return "exq_sales_g" if "sales" in rest else "exq_profit_g" if re.search(r"\b(np|profit)\b", rest) else None
    if re.search(r"\b(op|operating profit|ebitda)\b", rest):
        return "exq_op"
    if re.search(r"\b(np|net profit|profit|pat)\b", rest):
        return "exq_profit"
    if "eps" in rest:
        return "exq_eps"
    if "sales" in rest or "revenue" in rest:
        return "exq_sales"
    return None


TOP_RATIO_NAMES = {
    "market cap": "market_cap", "current price": "price", "stock p/e": "pe",
    "book value": "book_value", "dividend yield": "dividend_yield",
    "roce": "roce", "roe": "roe", "face value": "face_value",
}
RANGE_TITLES = {
    "compounded sales growth": "sales_growth", "compounded profit growth": "profit_growth",
    "stock price cagr": "stock_cagr", "return on equity": "roe",
}
RANGE_PERIODS = {"10 years": "10y", "5 years": "5y", "3 years": "3y", "1 year": "1y",
                 "ttm": "ttm", "last year": "last_year"}


# Screener's internal company id (used for its price chart), e.g. /company/source/quarter/1285561/6/2024/
COMPANY_ID_RE = re.compile(r'data-company-id="(\d+)"|/(?:company/source/quarter|ai/company|api/company)/(\d+)/')

# The numbers the marks system needs - used to pick the more complete page (consolidated / standalone)
SCORE_INPUTS = ("sales_growth_qtr_yoy", "sales_growth_ttm", "eps_latest_qtr", "eps_prev_qtr", "opm_latest_qtr",
                "opm_avg_prev", "fixed_assets_latest", "debtor_days", "fii_dii_latest", "shareholders_latest")


def completeness(m):
    return sum(1 for k in SCORE_INPUTS if m.get(k) is not None)


# ---------------------------------------------------------------- helpers
def _num(text):
    if text is None:
        return None
    t = text.replace(",", "").replace("\xa0", " ")
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    return float(m.group()) if m else None


def _label(text):
    t = (text or "").replace("\xa0", " ").replace("+", " ")
    return re.sub(r"\s+", " ", t).strip().lower()


def _table(soup, section_id):
    sec = soup.find(id=section_id)
    if not sec:
        return [], {}
    table = sec.select_one("table.data-table") or sec.find("table")
    if not table:
        return [], {}
    head = [th.get_text(" ", strip=True) for th in table.select("thead th")][1:]
    rows = {}
    for tr in table.select("tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:
            continue
        rows[_label(tds[0].get_text(" ", strip=True))] = [_num(td.get_text(" ", strip=True)) for td in tds[1:]]
    return head, rows


def _row(rows, *names):
    for n in names:
        if n in rows:
            return rows[n]
    for n in names:
        for k, v in rows.items():
            if k.startswith(n):
                return v
    return None


def _last(values, skip_from_end=0):
    if not values:
        return None
    vals = values[: len(values) - skip_from_end] if skip_from_end else values
    for v in reversed(vals):
        if v is not None:
            return v
    return None


def _pct(new, old):
    if new is None or old is None or old <= 0:
        return None
    return round((new - old) / old * 100, 2)


# ---------------------------------------------------------------- parsing
def _about(soup, limit=1000):
    """Screener's company description ("About") and "Key Points" as plain text, or ""."""
    parts = []
    for sel in (".company-profile .about", ".company-profile .commentary", ".about", ".commentary"):
        for el in soup.select(sel):
            t = el.get_text(" ", strip=True)
            if t and t not in parts and not any(t in p for p in parts):
                parts.append(t)
        if len(parts) >= 2:
            break
    txt = " ".join(parts)
    txt = re.sub(r"\[\s*\d+\s*\]", "", txt)                       # source markers [1]
    txt = re.sub(r"\[?\s*(edit about|add key points|Read More|Read Less)\s*\]?", "", txt, flags=re.I)
    txt = re.sub(r"\s+([,.;:])", r"\1", re.sub(r"\s+", " ", txt)).strip()
    if len(txt) > limit:
        txt = txt[:limit].rsplit(" ", 1)[0] + "…"
    return txt


def parse_company_page(html):
    soup = BeautifulSoup(html, "lxml")
    m = {}
    h1 = soup.find("h1")
    m["_name"] = h1.get_text(" ", strip=True) if h1 else None
    # Exchange codes from the BSE / NSE links at the top of the page
    bse = re.search(r"bseindia\.com/stock-share-price/[^\"']*?/(\d{6})/?[\"']", html)
    nse = re.search(r"nseindia\.com/get-quotes/equity\?symbol=([A-Za-z0-9&%\-_.]+)", html)
    m["_bse"] = bse.group(1) if bse else ""
    m["_nse"] = nse.group(1).replace("%26", "&").upper() if nse else ""
    cid = COMPANY_ID_RE.search(html)
    if cid:
        m["_company_id"] = cid.group(1) or cid.group(2)
    # Screener's 4-level classification (Peer comparison): Broad Sector > Sector > Broad Industry > Industry
    path = []
    for level in ("Broad Sector", "Sector", "Broad Industry", "Industry"):
        a_ = soup.find("a", attrs={"title": level}, href=re.compile(r"/market/"))
        path.append(a_.get_text(" ", strip=True) if a_ else "")
    if any(path):
        m["sector_path"] = path
    # "About" + "Key Points" text of the company (Business Overview box on the dashboard, 30 Nov 2026)
    about = _about(soup)
    if about:
        m["about"] = about

    # Top ratios box
    for li in soup.select("#top-ratios li"):
        name_el = li.select_one(".name")
        if not name_el:
            continue
        label = _label(name_el.get_text(" ", strip=True))
        numbers = [_num(s.get_text()) for s in li.select(".number")]
        if label.startswith("high / low") and len(numbers) >= 2:
            m["high_52w"], m["low_52w"] = numbers[0], numbers[1]
            continue
        key = TOP_RATIO_NAMES.get(label) or _expected(label) or re.sub(r"[^a-z0-9]+", "_", label).strip("_")
        if numbers:
            m[key] = numbers[0]
    if m.get("price") and m.get("high_52w"):
        m["away_from_52w_high"] = round((m["high_52w"] - m["price"]) / m["high_52w"] * 100, 2)

    # Growth / return range tables (under Profit & Loss)
    for t in soup.select("table.ranges-table"):
        th = t.find("th")
        title = _label(th.get_text(" ", strip=True)) if th else ""
        prefix = RANGE_TITLES.get(title)
        if not prefix:
            continue
        for tr in t.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) == 2:
                period = RANGE_PERIODS.get(_label(tds[0].get_text()).rstrip(":"))
                if period:
                    m[f"{prefix}_{period}"] = _num(tds[1].get_text())

    # Quarterly results. "Same period last year" is found by DATE (Sep 2026 -> Sep 2025),
    # so half-yearly SME tables and mixed quarter/half-year tables are handled correctly.
    q_head, q = _table(soup, "quarters")
    m["result_period_months"] = _period_months(q_head)
    ly = _same_period_last_year(q_head)  # column index, or None
    q_sales = _row(q, "sales", "revenue")
    q_profit = _row(q, "net profit")
    q_opm = _row(q, "opm %", "financing margin %")
    q_eps = _row(q, "eps in rs", "eps")
    q_pbt, q_int = _row(q, "profit before tax"), _row(q, "interest")
    if ly is not None:
        if q_sales and len(q_sales) == len(q_head):
            m["sales_growth_qtr_yoy"] = _pct(q_sales[-1], q_sales[ly])
        if q_profit and len(q_profit) == len(q_head):
            m["profit_growth_qtr_yoy"] = _pct(q_profit[-1], q_profit[ly])
        if q_opm and len(q_opm) == len(q_head):
            m["opm_same_qtr_last_year"] = q_opm[ly]
    if q_opm:
        m["opm_latest_qtr"] = q_opm[-1]
        # average OPM of the 4 quarters before the latest one (half-yearly results: the 2 halves before it = 1 year)
        k = 2 if m["result_period_months"] == 6 else 4
        prev = [x for x in q_opm[-1 - k:-1] if x is not None]
        if len(prev) == k:
            m["opm_avg_prev"] = round(sum(prev) / k, 2)
            m["opm_avg_periods"] = k
    if q_eps and len(q_eps) >= 2:
        m["eps_latest_qtr"], m["eps_prev_qtr"] = q_eps[-1], q_eps[-2]
    if q_head and q_sales and len(q_sales) == len(q_head):
        n = min(8, len(q_head))
        cut = lambda r: list(r[-n:]) if r and len(r) == len(q_head) else []  # noqa: E731
        m["_quarters"] = {"t": q_head[-n:], "sales": cut(q_sales), "profit": cut(q_profit),
                          "opm": cut(q_opm), "eps": cut(q_eps)}

    # Annual P&L
    pl_head, pl = _table(soup, "profit-loss")
    has_ttm = bool(pl_head) and pl_head[-1].upper() == "TTM"
    np_row = _row(pl, "net profit")
    m["net_profit_ttm"] = _last(np_row)
    m["opm_last_year"] = _last(_row(pl, "opm %", "financing margin %"), 1 if has_ttm else 0)
    pbt, interest = _row(pl, "profit before tax"), _row(pl, "interest")
    skip = 1 if has_ttm else 0
    pbt_ly, int_ly = _last(pbt, skip), _last(interest, skip)
    if pbt_ly is not None and int_ly is not None:
        m["interest_coverage"] = 999.0 if int_ly == 0 else round((pbt_ly + int_ly) / int_ly, 2)

    # Balance sheet -> debt to equity
    bs_head, bs = _table(soup, "balance-sheet")
    eq, res, borrow = _last(_row(bs, "equity capital")), _last(_row(bs, "reserves")), _last(_row(bs, "borrowings"))
    if eq is not None and res is not None and (eq + res) > 0:
        m["debt_to_equity"] = round((borrow or 0) / (eq + res), 2)
    fa, cwip = _row(bs, "fixed assets", "net block"), _row(bs, "cwip")
    if fa and len(fa) >= 2 and fa[-1] is not None and fa[-2] is not None:
        c_now = (cwip[-1] or 0) if cwip else 0
        c_prev = (cwip[-2] or 0) if cwip and len(cwip) >= 2 else 0
        m["fixed_assets_latest"], m["fixed_assets_prev"] = fa[-1] + c_now, fa[-2] + c_prev

    # Cash flow -> CFO / Net profit
    cf_head, cf = _table(soup, "cash-flow")
    cfo = _row(cf, "cash from operating activity")
    if cfo and np_row and pl_head:
        annual_np = dict(zip(pl_head, np_row))
        pairs = [(c, annual_np.get(h)) for h, c in zip(cf_head, cfo)
                 if c is not None and annual_np.get(h) is not None]
        if pairs:
            c, p = pairs[-1]
            m["cfo_to_profit_latest"] = round(c / p, 2) if p > 0 else None
            last5 = pairs[-5:]
            sp = sum(p for _, p in last5)
            m["cfo_to_profit_5y"] = round(sum(c for c, _ in last5) / sp, 2) if sp > 0 else None

            last3 = pairs[-3:]
            s3 = sum(p for _, p in last3)
            if len(last3) == 3:
                m["cfo_to_profit_3y"] = round(sum(c for c, _ in last3) / s3, 2) if s3 > 0 else -1.0

    # Quarterly ROE / ROCE (Screener shows only yearly ones): each quarter's profit x 4 (half-year x 2) divided by
    # the equity / capital employed of the latest balance sheet on or before that quarter
    _quarterly_returns(m, q_head, q_profit, q_pbt, q_int, bs_head, bs)

    # TTM PEG = P/E / TTM profit growth
    pe, g_ttm = m.get("pe"), m.get("profit_growth_ttm")
    if pe is not None and g_ttm is not None:
        m["peg_ttm"] = round(pe / g_ttm, 2) if g_ttm > 0 and pe > 0 else 99.0

    # Ratios
    _, r = _table(soup, "ratios")
    m["debtor_days"] = _last(_row(r, "debtor days"))
    m["working_capital_days"] = _last(_row(r, "working capital days"))

    # Shareholding
    prom = None
    _, sh = _table(soup, "quarterly-shp")
    if not sh:
        _, sh = _table(soup, "shareholding")
    prom = _row(sh, "promoters")
    if prom:
        vals = [v for v in prom if v is not None]
        if vals:
            m["promoter_holding"] = vals[-1]
            if len(vals) >= 5:
                m["promoter_change_1y"] = round(vals[-1] - vals[-5], 2)
    elif sh:
        m["promoter_holding"] = 0.0  # company with no promoters listed
    if sh:
        fii, dii = _row(sh, "fiis"), _row(sh, "diis")
        if fii or dii:
            n = max(len(fii or []), len(dii or []))

            def inst(i):
                return sum((r[i] or 0) for r in (fii, dii) if r and len(r) == n)
            if n >= 2:
                m["fii_dii_latest"], m["fii_dii_prev"] = round(inst(-1), 2), round(inst(-2), 2)
        else:
            m["fii_dii_latest"] = m["fii_dii_prev"] = 0.0
        holders = _row(sh, "no. of shareholders", "no of shareholders")
        if holders and len(holders) >= 2 and holders[-1] is not None and holders[-2] is not None:
            m["shareholders_latest"], m["shareholders_prev"] = holders[-1], holders[-2]

    _mgmt_metrics(m, pl_head, pl, bs, r, prom)
    return {k: v for k, v in m.items() if v is not None}


def _avail(row, i):
    """row[i] when it exists and is a number (i negative = from the end)."""
    try:
        v = row[i]
    except (IndexError, TypeError):
        return None
    return v


def _mgmt_metrics(m, pl_head, pl, bs, r, prom):
    """Management checklist numbers the robot reads itself from the same Screener page (18 Dec 2026).
    mg_other_inc_pct   other income as % of profit before tax (last full year)
    mg_inc_roce        return on the NEW capital of the last 3 years: extra EBIT / extra capital employed (%)
    mg_cwip_pct        capital work in progress as % of fixed assets + CWIP (latest balance sheet)
    mg_cwip_years      of the last 3 balance sheets, how many had CWIP above 25% (a project that is not finishing)
    mg_payout_3y       average dividend payout % of the last 3 full years
    mg_roce_3y_ago     ROCE % three years ago (trend)        mg_debtor_days_3y_ago / mg_inv_days(_3y_ago)
    mg_prom_change_3y  promoter holding change over 12 quarters (points)   mg_networth  equity + reserves (Rs cr)"""
    try:
        has_ttm = bool(pl_head) and pl_head[-1].upper() == "TTM"
        skip = 1 if has_ttm else 0
        oi, pbt, intr = _row(pl, "other income"), _row(pl, "profit before tax"), _row(pl, "interest")
        o, b = _last(oi, skip), _last(pbt, skip)
        if o is not None and b is not None and b > 0:
            m["mg_other_inc_pct"] = round(o / b * 100, 1)
        pay = _row(pl, "dividend payout %", "dividend payout")
        if pay:
            vals = [v for v in (pay[:len(pay) - skip] if skip else pay) if v is not None][-3:]
            if vals:
                m["mg_payout_3y"] = round(sum(vals) / len(vals), 1)
        eq, res, bor = _row(bs, "equity capital"), _row(bs, "reserves"), _row(bs, "borrowings")
        if eq and res:
            nw = (_last(eq) or 0) + (_last(res) or 0)
            m["mg_networth"] = round(nw, 1)

        def ce(i):
            e, rr, bb = _avail(eq, i), _avail(res, i), _avail(bor, i) if bor else 0
            return None if e is None or rr is None else e + rr + (bb or 0)
        # annual EBIT (PBT + interest), full years only
        if pbt and intr:
            yrs = len(pbt) - skip
            if yrs >= 4 and eq and len(eq) >= 4:
                e_now = (_avail(pbt, yrs - 1) or 0) + (_avail(intr, yrs - 1) or 0)
                e_old = (_avail(pbt, yrs - 4) or 0) + (_avail(intr, yrs - 4) or 0)
                c_now, c_old = ce(-1), ce(-4)
                if c_now is not None and c_old is not None:
                    dc = c_now - c_old
                    if dc > 0.05 * max(c_old, 1):
                        m["mg_inc_roce"] = round((e_now - e_old) / dc * 100, 1)
        fa, cw = _row(bs, "fixed assets", "net block"), _row(bs, "cwip")
        if fa and cw:
            pct = []
            for i in (-1, -2, -3):
                f, c = _avail(fa, i), _avail(cw, i)
                if f is not None and c is not None and (f + c) > 0:
                    pct.append(c / (f + c) * 100)
            if pct:
                m["mg_cwip_pct"] = round(pct[0], 1)
                m["mg_cwip_years"] = sum(1 for x in pct if x > 25)
        roce = _row(r, "roce %", "roce")
        if roce and len(roce) >= 4 and roce[-4] is not None:
            m["mg_roce_3y_ago"] = roce[-4]
        dd = _row(r, "debtor days")
        if dd and len(dd) >= 4 and dd[-4] is not None:
            m["mg_debtor_days_3y_ago"] = dd[-4]
        inv = _row(r, "inventory days")
        if inv:
            m["mg_inv_days"] = _last(inv)
            if len(inv) >= 4 and inv[-4] is not None:
                m["mg_inv_days_3y_ago"] = inv[-4]
        if prom:
            vals = [v for v in prom if v is not None]
            if len(vals) >= 13:
                m["mg_prom_change_3y"] = round(vals[-1] - vals[-13], 2)
        # Business checklist numbers (18 Dec 2026): margin stability, pricing power, down years, asset turnover
        sales, opm = _row(pl, "sales", "revenue"), _row(pl, "opm %", "financing margin %")
        full = len(pl_head) - skip
        heads = pl_head[:full]
        if opm and len(opm) >= full:
            ov = [(h, v) for h, v in zip(heads, opm[:full]) if v is not None][-10:]
            if len(ov) >= 4:
                vals = [v for _, v in ov]
                avg = sum(vals) / len(vals)
                m["bz_opm_avg"] = round(avg, 1)
                m["bz_opm_sd"] = round((sum((v - avg) ** 2 for v in vals) / len(vals)) ** 0.5, 1)
                m["bz_opm_years"] = len(vals)
                by = {h[-4:]: v for h, v in ov}
                base = [by[y] for y in ("2019", "2020", "2021") if y in by]
                hit = [by[y] for y in ("2022", "2023") if y in by]
                if base and hit:
                    m["bz_pricing"] = round(min(hit) - sum(base) / len(base), 1)
        if sales and len(sales) >= full:
            sv = [v for v in sales[:full] if v is not None][-11:]
            if len(sv) >= 4:
                m["bz_sales_down"] = sum(1 for a_, b_ in zip(sv, sv[1:]) if b_ < a_)
                m["bz_sales_years"] = len(sv) - 1
            last_sales = _last(sales, skip)
            if fa and last_sales:
                f0, c0 = _avail(fa, -1), (_avail(cw, -1) if cw else 0) or 0
                if f0 is not None and f0 + c0 > 0:
                    m["bz_asset_turn"] = round(last_sales / (f0 + c0), 2)
        # Tax expense in the P&L per full year = profit before tax x tax % (24 Dec 2026: cash tax ratio)
        taxp = _row(pl, "tax %")
        if pbt and taxp and len(taxp) >= full:
            te = {}
            for h, b_, t_ in zip(heads, pbt[:full], taxp[:full]):
                if b_ is not None and t_ is not None:
                    te[h] = round(b_ * t_ / 100, 2)
            if te:
                m["_tax_exp"] = te
        m["mg_v"] = 3       # 1 = management numbers, 2 = + business numbers, 3 = + cash tax ratio
    except Exception:   # a page layout surprise must never stop the normal marks
        pass


SNAPSHOT_KEYS = ("market_cap", "price", "high_52w", "low_52w", "pe", "book_value", "dividend_yield",
                 "roce", "roe", "roe_3y", "sales_growth_ttm", "sales_growth_3y", "sales_growth_5y",
                 "profit_growth_ttm", "profit_growth_3y", "profit_growth_5y", "sales_growth_qtr_yoy",
                 "profit_growth_qtr_yoy", "opm_latest_qtr", "opm_last_year", "net_profit_ttm",
                 "debt_to_equity", "interest_coverage", "cfo_to_profit_5y", "debtor_days",
                 "working_capital_days", "promoter_holding", "promoter_change_1y", "fii_dii_latest",
                 "shareholders_latest", "result_period_months", "sector_path", "about",
                 "exq_sales_g", "exq_profit_g", "exq_op", "exq_profit", "exq_eps", "exq_sales",
                 "mg_other_inc_pct", "mg_inc_roce", "mg_cwip_pct", "mg_cwip_years", "mg_payout_3y", "mg_roce_3y_ago",
                 "mg_debtor_days_3y_ago", "mg_inv_days", "mg_inv_days_3y_ago", "mg_prom_change_3y", "mg_networth", "mg_v",
                 "bz_opm_avg", "bz_opm_sd", "bz_opm_years", "bz_pricing", "bz_sales_down", "bz_sales_years", "bz_asset_turn",
                 "cash_tax_3y", "cash_tax_1y")


def snapshot(m, today=""):
    """The Screener numbers shown on the dashboard's Fundamentals tab."""
    snap = {k: m[k] for k in SNAPSHOT_KEYS if m.get(k) is not None}
    if m.get("_quarters"):
        snap["quarters"] = m["_quarters"]
    snap["basis"] = "Consolidated" if "consolidated" in m.get("_path", "") else "Standalone"
    snap["as_of"] = today
    if logged_in():
        snap["exq_read"] = 1      # Screener's expected quarterly numbers were looked for on this read
    return snap


def _get(s, url):
    for attempt in range(3):
        if storage.screener_blocked():
            return None   # Screener is blocking us (or the run is out of time): try again on the next run
        try:
            r = s.get(url, headers=HEADERS, timeout=30)
        except requests.RequestException:
            time.sleep(5 * (attempt + 1))
            continue
        storage.screener_answer(r.status_code)
        if r.status_code == 429:
            time.sleep(20 * (attempt + 1))
            continue
        return r
    return None


def fetch_metrics(code, consolidated=True, session=None, pause=2.0):
    """Download the Screener page for one company and return its metrics (or None).

    Some companies have a consolidated page that is missing most numbers (e.g. Shanti Gold),
    so when the first page is incomplete the other one is read too, and the more complete one is used.
    """
    s = session or requests.Session()
    paths = [f"/company/{code}/consolidated/", f"/company/{code}/"] if consolidated else \
            [f"/company/{code}/", f"/company/{code}/consolidated/"]
    best = None
    for path in paths:
        r = _get(s, BASE + path)
        time.sleep(pause)
        if r is None or r.status_code != 200:
            continue
        metrics = parse_company_page(r.text)
        if logged_in():
            LOGIN_SEEN["pages"] += 1
            if "/logout" in r.text or any(k.startswith("exq_") for k in metrics):
                LOGIN_SEEN["ok"] += 1
        metrics["_path"] = path
        if best is None or completeness(metrics) > completeness(best):
            best = metrics
        if completeness(best) == len(SCORE_INPUTS):
            break
    if best is not None:
        add_outlook(best, code)
        best["_code"] = code
        try:
            add_cash_tax(best, s, pause)
        except Exception:   # never stop the normal marks for this
            pass
    return best


def _num_txt(v):
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def cash_tax_ratio(direct_taxes, tax_exp, years=3):
    """Cash tax ÷ tax expense. direct_taxes = {"Mar 2026": -12.3, ...} from the cash flow (taxes paid are negative),
    tax_exp = {"Mar 2026": 13.1, ...} from the P&L. Returns (ratio over the last `years` common years, latest year ratio)."""
    common = [h for h in tax_exp if h in direct_taxes and direct_taxes[h] is not None and tax_exp[h] is not None]
    common.sort(key=lambda h: _month_index(h) or 0)
    if not common:
        return None, None
    last = common[-years:]
    if all(abs(direct_taxes[h]) < 0.005 for h in last):
        return None, None     # no tax line in the cash flow (often not shown separately by small companies) = not known
    paid = sum(-direct_taxes[h] for h in last)
    exp = sum(tax_exp[h] for h in last)
    r3 = round(paid / exp, 2) if exp > 0 else None
    h = common[-1]
    r1 = round(-direct_taxes[h] / tax_exp[h], 2) if tax_exp[h] > 0 else None
    return r3, r1


def add_cash_tax(m, s, pause=2.0):
    """Cash tax to tax expense (24 Dec 2026, Sacheen): taxes actually paid in cash (cash flow, 'Direct taxes') vs the
    tax charged in the P&L. Reads Screener's cash-flow break-up for the company."""
    cid, te = m.get("_company_id"), m.pop("_tax_exp", None)
    if not cid or not te:
        return m
    cons = "consolidated" if "consolidated" in m.get("_path", "") else ""
    url = f"{BASE}/api/company/{cid}/schedules/?parent=Cash+from+Operating+Activity&section=cash-flow&consolidated={cons}"
    r = _get(s, url)
    time.sleep(pause)
    if r is None or r.status_code != 200:
        return m
    data = r.json()
    row = next((v for k, v in data.items() if "direct tax" in k.lower() and isinstance(v, dict)), None)
    if not row:
        return m
    dt = {h: _num_txt(v) for h, v in row.items() if _month_index(h)}
    r3, r1 = cash_tax_ratio(dt, te)
    if r3 is not None:
        m["cash_tax_3y"] = r3
    if r1 is not None:
        m["cash_tax_1y"] = r1
    return m


OUTLOOK_FILE = "outlook.json"   # written by Claude after reading concalls / PPTs / announcements (on your request)


def add_outlook(m, code, today=None):
    """Management outlook mark from data/outlook.json: {"CODE": {"ok": true, "note": "...", "date": "2026-11-07",
    "until": "2027-02-05"}}. Used until its "until" date (about 90 days = until the next results)."""
    from datetime import date
    entry = (storage.load_json(OUTLOOK_FILE, {}) or {}).get(str(code).upper())
    today = today or date.today().isoformat()
    if isinstance(entry, dict) and isinstance(entry.get("ok"), bool) and str(entry.get("until", "")) >= today:
        m["outlook_ok"] = entry["ok"]
        m["outlook_note"] = f"{entry.get('note', '')} (checked {entry.get('date', '')})".strip()
    return m


# ---------------------------------------------------------------- scoring (your marks system)
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun",
                                       "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _month_index(h):
    mm = re.match(r"([A-Za-z]{3})\w*\s+(\d{4})", (h or "").strip())
    if mm and mm.group(1).lower() in MONTHS:
        return int(mm.group(2)) * 12 + MONTHS[mm.group(1).lower()]
    return None


def _same_period_last_year(head):
    """Index of the column exactly 12 months before the latest column, or None."""
    idx = [_month_index(h) for h in head or []]
    if not idx or idx[-1] is None:
        return None
    target = idx[-1] - 12
    return idx.index(target) if target in idx else None


def _quarterly_returns(m, q_head, q_np, q_pbt, q_int, bs_head, bs):
    n = len(q_head or [])
    if not n or not bs_head:
        return
    eq_cap, reserves, borrow = _row(bs, "equity capital"), _row(bs, "reserves"), _row(bs, "borrowings")
    if not eq_cap or not reserves or len(eq_cap) != len(bs_head):
        return
    q_idx, b_idx = [_month_index(h) for h in q_head], [_month_index(h) for h in bs_head]

    def bal(i):  # balance sheet column for result column i
        cols = [k for k, x in enumerate(b_idx) if x is not None and q_idx[i] is not None and x <= q_idx[i]]
        k = cols[-1] if cols else next((k for k, x in enumerate(b_idx) if x is not None), None)
        if k is None or eq_cap[k] is None or reserves[k] is None:
            return None, None
        equity = eq_cap[k] + reserves[k]
        return equity, equity + ((borrow[k] or 0) if borrow and len(borrow) == len(bs_head) else 0)

    def per_year(i):  # 4 for a quarter, 2 for a half-year
        a, b = (q_idx[i - 1], q_idx[i]) if i > 0 else (q_idx[0], q_idx[1] if n > 1 else None)
        return 12 / (b - a) if a is not None and b is not None and b > a else 4

    roe, roce = [None] * n, [None] * n
    for i in range(n):
        equity, cap = bal(i)
        if not equity or equity <= 0:
            continue
        k = per_year(i)
        if q_np and len(q_np) == n and q_np[i] is not None:
            roe[i] = q_np[i] * k / equity * 100
        if q_pbt and q_int and len(q_pbt) == n and len(q_int) == n and q_pbt[i] is not None and cap > 0:
            roce[i] = (q_pbt[i] + (q_int[i] or 0)) * k / cap * 100
    prev = 2 if m.get("result_period_months") == 6 else 4
    for name, vals in (("roe_q", roe), ("roce_q", roce)):
        if n > prev and vals[-1] is not None and all(v is not None for v in vals[-1 - prev:-1]):
            m[f"{name}_latest"] = round(vals[-1], 2)
            m[f"{name}_avg"] = round(sum(vals[-1 - prev:-1]) / prev, 2)


def _period_months(head):
    """Months between the last two result columns: 3 = quarterly, 6 = half-yearly."""
    idx = []
    for h in head or []:
        mm = re.match(r"([A-Za-z]{3})\w*\s+(\d{4})", h.strip())
        if mm and mm.group(1).lower() in MONTHS:
            idx.append(int(mm.group(2)) * 12 + MONTHS[mm.group(1).lower()])
    if len(idx) >= 2 and idx[-1] > idx[-2]:
        return idx[-1] - idx[-2]
    return 3


def score(m, cfg, extra=None):
    """Automatic part of your fundamental marks.

    Returns (marks, max_marks, items). Each item: (label, got, out_of, detail).
    A check with missing data gets 0 marks and detail 'n/a'.
    extra: also the Business / Management / Future checks (default: when rules.yaml says extra_marks: on).
    """
    w = cfg.get("auto_marks", {})
    if extra is None:
        extra = extra_mode(cfg) == "on"
    tol = float(cfg.get("stable_tolerance_pct", 2)) / 100
    mtol = float(cfg.get("margin_tolerance_points", 1))
    # margin_tolerance_pct (7 Nov 2026): OPM may be this % below the average (10 = at least 90% of it);
    # when it is set, it is used instead of margin_tolerance_points
    mpct = cfg.get("margin_tolerance_pct")
    items = []

    def add(key, label, ok, detail):
        out_of = float(w.get(key, 0))
        if out_of:
            items.append((label, out_of if ok else 0.0, out_of, detail if ok is not None else "n/a"))

    g = m.get
    # P&L 1 - quarter sales growth >= 0.8 x TTM sales growth
    qs, ts = g("sales_growth_qtr_yoy"), g("sales_growth_ttm")
    add("q_sales_growth", "Q-Sales growth", None if qs is None or ts is None else qs >= 0.8 * ts,
        f"{qs:g}% vs needed {0.8 * ts:.1f}%" if qs is not None and ts is not None else "")
    # P&L 2 - latest quarter EPS >= 0.8 x previous quarter EPS
    e1, e0 = g("eps_latest_qtr"), g("eps_prev_qtr")
    add("q_eps", "Q-EPS", None if e1 is None or e0 is None else e1 >= e0 - 0.2 * abs(e0),
        f"EPS {e1:g} vs prev {e0:g}" if e1 is not None and e0 is not None else "")
    # P&L 3 - latest quarter OPM at least the average OPM of the 4 quarters before it (changed 7 Nov 2026;
    # was: vs the same quarter last year). Half-yearly results: average of the 2 halves before it.
    o1, o0 = g("opm_latest_qtr"), g("opm_avg_prev")
    per = "2 half-years" if g("opm_avg_periods") == 2 else "4 quarters"
    need_m = None
    if o1 is not None and o0 is not None:
        need_m = o0 - abs(o0) * float(mpct) / 100 if mpct is not None else o0 - mtol
    add("margin", "Margin vs 4Q average", None if need_m is None else o1 >= need_m - 1e-9,
        f"OPM {o1:g}% vs {o0:g}% avg of previous {per} (needs {need_m:.2f}%)" if need_m is not None else "")
    # Balance sheet 1 - fixed assets increased or stable
    f1, f0 = g("fixed_assets_latest"), g("fixed_assets_prev")
    add("fixed_assets", "Fixed assets stable/up", None if f1 is None or f0 is None else f1 >= f0 * (1 - tol),
        f"{f1:g} vs {f0:g} Cr" if f1 is not None and f0 is not None else "")
    # Balance sheet 2 - receivables < 0.5 x revenue  (= debtor days below 182.5)
    dd = g("debtor_days")
    add("receivables", "Receivables < 0.5×Revenue", None if dd is None else dd < 182.5,
        f"debtor days {dd:g}" if dd is not None else "")
    # Holding 1 - FII + DII holding increased
    i1, i0 = g("fii_dii_latest"), g("fii_dii_prev")
    add("fii_dii", "FII/DII buying", None if i1 is None or i0 is None else i1 > i0,
        f"{i1:g}% vs {i0:g}%" if i1 is not None and i0 is not None else "")
    # Holding 2 - number of shareholders decreased or stable
    h1, h0 = g("shareholders_latest"), g("shareholders_prev")
    add("shareholders", "Shareholders stable/down", None if h1 is None or h0 is None else h1 <= h0 * (1 + tol),
        f"{h1:,.0f} vs {h0:,.0f}" if h1 is not None and h0 is not None else "")

    if extra:
        _extra_checks(m, cfg, add, items)
    got = sum(i[1] for i in items)
    out_of = sum(i[2] for i in items)
    return round(got, 2), round(out_of, 2), items


def extra_mode(cfg):
    """rules.yaml extra_marks -> "on" / "preview" / "off". (YAML reads a bare on / off as true / false.)"""
    v = cfg.get("extra_marks", "off")
    if v is True or str(v).strip().lower() in ("on", "true", "yes"):
        return "on"
    return "preview" if str(v).strip().lower() == "preview" else "off"


def _extra_checks(m, cfg, add, items=None):
    """Business (2), Management (1) and Future (2) - rules given 7 Nov 2026."""
    g = m.get
    x = cfg.get("extra_rules", {}) or {}
    keep = 1 - float(x.get("return_tolerance_pct", 15)) / 100

    def at_least(latest, avg):
        return latest >= avg - abs(avg) * (1 - keep) - 1e-9

    # Business: latest quarter ROE AND ROCE both at least 85% of their previous 4-quarter average (2 marks only if both)
    r1, r0, c1, c0 = g("roe_q_latest"), g("roe_q_avg"), g("roce_q_latest"), g("roce_q_avg")
    ok = None if None in (r1, r0, c1, c0) else (at_least(r1, r0) and at_least(c1, c0))
    add("business_roe_roce", "ROE & ROCE vs 4Q average", ok,
        f"ROE {r1:g}% vs avg {r0:g}%, ROCE {c1:g}% vs avg {c0:g}% (need {keep * 100:g}% of avg)" if ok is not None else "")
    # Management
    pm, pmin = g("promoter_holding"), float(x.get("promoter_min", 45))
    add("promoter", f"Promoter ≥ {pmin:g}%", None if pm is None else pm >= pmin, f"promoter {pm:g}%" if pm is not None else "")
    cr, cmin = g("cfo_to_profit_3y"), float(x.get("cfo_profit_min_pct", 50))
    add("cfo_3y", f"Cash from ops ≥ {cmin:g}% of profit (3y)", None if cr is None else cr * 100 >= cmin,
        (f"{cr * 100:.0f}% of net profit" if cr >= 0 else "3-year profit not positive") if cr is not None else "")
    # Future
    pg, gmin = g("profit_growth_ttm"), float(x.get("ttm_profit_growth_min", 25))
    add("ttm_profit_growth", f"TTM profit growth ≥ {gmin:g}%", None if pg is None else pg >= gmin,
        f"TTM profit growth {pg:g}%" if pg is not None else "")
    peg, pmax = g("peg_ttm"), float(x.get("peg_max", 1))
    add("ttm_peg", f"TTM PEG ≤ {pmax:g}", None if peg is None else peg <= pmax,
        (f"PEG {peg:g} (P/E {g('pe'):g} ÷ growth {pg:g}%)" if peg != 99.0 else "no TTM profit growth") if peg is not None else "")
    # Future outlook from investor PPT / concall / announcements (1 mark): only for stocks that have been checked
    # (data/outlook.json); a stock not checked yet is not marked down - the mark is simply left out
    o = g("outlook_ok")
    if o is not None:
        add("outlook", "Management outlook (1 year)", o, str(g("outlook_note") or ""))
    # Sunrise sector (1 Dec 2026): 2 marks when the stock's sector scores 7+/10, 1 above 4, 0.5 up to 4 (0 = not ranked).
    # Sector not known yet (brand-new stock): this mark is left out, like the outlook.
    sc = g("sunrise_score")
    if sc is None and g("_code"):
        try:
            import sunrise
            sc = sunrise.stock_score(g("_code"), {"sector_path": g("sector_path")})
        except Exception:
            sc = None
    out_of = float((cfg.get("auto_marks") or {}).get("sunrise", 0))
    if sc is not None and out_of:
        import sunrise
        mk = min(sunrise.marks(float(sc), cfg), out_of)
        items.append(("Sunrise sector", mk, out_of, f"sector score {sc:g}/10"))


def on_full_scale(got, out_of, cfg):
    """Convert automatic marks to your 11-mark scale, e.g. 4/6 -> 7.3/11."""
    full = float(cfg.get("full_marks", 11))
    return math.floor(got / out_of * full * 10 + 0.5 + 1e-9) / 10 if out_of else 0.0  # 8.25 -> 8.3


def passes(got, out_of, pass_marks, cfg):
    """Passes when the score shown on the 11-mark scale (rounded to 0.1, e.g. 4.5 of 10 -> 5.0/11) is at least
    pass_marks - the same number you see on Telegram and the dashboard (7 Nov 2026)."""
    return out_of > 0 and on_full_scale(got, out_of, cfg) >= float(pass_marks) - 1e-9


def short_reason(items, limit=3):
    """Text of the checks that did not get marks."""
    missed = [f"{label} ({detail})" if detail else label for label, got, _, detail in items if got == 0]
    return "; ".join(missed[:limit]) + (" …" if len(missed) > limit else "")
