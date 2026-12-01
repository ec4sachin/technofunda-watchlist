"""Business Overview box (30 Nov 2026): sub-sector of each stock + its sunrise-sector score out of 10.

data/sunrise_sectors.json (written by Claude):
  "sectors": [{rank, score, name, why}, ...]   every sector theme of the list, rank 1 = 10/10 ... last rank ~0.3/10
  "map": {sub-sector: sector name}              where each sub-sector belongs
  "sector_default": {broad sector: sector name} for a new sub-sector that is not in "map" yet
  "company": {CODE: [sector name, why]}         placed by what the company really sells (overrides the sub-sector)"""
import sectors
import storage

FILE = "sunrise_sectors.json"


def score(sub, cfg, broad="", code=""):
    """{rank, score, name, by} of the sector a stock belongs to, or {"score": 0} when none matches.
    by = "company" (placed by what it sells), "sub" (its sub-sector) or "sector" (its broad sector)."""
    comp = (cfg.get("company") or {}).get(code)
    if comp:
        name, by = comp[0], "company"
    elif (cfg.get("map") or {}).get(sub or ""):
        name, by = cfg["map"][sub], "sub"
    else:
        name, by = (cfg.get("sector_default") or {}).get(broad or ""), "sector"
    for s in cfg.get("sectors") or []:
        if name and s.get("name") == name:
            out = {"rank": s["rank"], "score": s["score"], "name": name, "by": by}
            if by == "company" and len(comp) > 1:
                out["why"] = comp[1]
            return out
    return {"score": 0}


def stock_score(code, snap=None, cfg=None, override=None):
    """Sunrise score (0.3-10) of one stock, or None when its sector is not known yet."""
    cfg = storage.load_json(FILE, {}) if cfg is None else cfg
    override = storage.load_json(sectors.OVERRIDE_FILE, {}) if override is None else override
    ss = sectors.sub_sector(snap or {}, override.get(code)) or ("", "")
    s = score(ss[1], cfg, ss[0], code)
    return s["score"] if s.get("rank") else None


def marks(sc, cfg_rules):
    """Marks for the sunrise score (rules of 1 Dec 2026): 7 or more = 2, above 4 = 1, above 0 = 0.5, else 0."""
    bands = (cfg_rules.get("extra_rules") or {}).get("sunrise_bands") or [[7, 2], [4.0001, 1], [0.0001, 0.5]]
    for low, mk in bands:
        if sc >= low - 1e-9:
            return float(mk)
    return 0.0


def view(sp, dt, snaps, cfg=None, override=None):
    """{"list": [all sectors], "how": text, "stocks": {CODE: {sector, sub, rank, score, name, by, why?}}} for the page."""
    cfg = storage.load_json(FILE, {}) if cfg is None else cfg
    override = storage.load_json(sectors.OVERRIDE_FILE, {}) if override is None else override
    out = {}
    for items in (sp, dt):
        for sym in items:
            ss = sectors.sub_sector((snaps or {}).get(sym), override.get(sym))
            if ss:
                out[sym] = {"sector": ss[0], "sub": ss[1], **score(ss[1], cfg, ss[0], sym)}
            elif (cfg.get("company") or {}).get(sym):
                out[sym] = {"sector": "", "sub": "", **score("", cfg, "", sym)}
    return {"list": cfg.get("sectors") or [], "how": cfg.get("how", ""), "as_of": cfg.get("as_of", ""), "stocks": out}
