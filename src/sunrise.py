"""Business Overview box (30 Nov 2026): sub-sector of each stock + its sunrise-sector score out of 10.

data/sunrise_sectors.json (written by Claude): {"sectors": [{rank, score, name, why}, ...], "map": {sub-sector: sector name}}
Score = 11 - rank of the sunrise sector the sub-sector belongs to (rank 1 = 10/10); not in the top 10 = 0/10."""
import sectors
import storage

FILE = "sunrise_sectors.json"


def score(sub, cfg):
    """{rank, score, name} of the sunrise sector of a sub-sector, or {"score": 0} when it is not in the top 10."""
    name = (cfg.get("map") or {}).get(sub or "")
    for s in cfg.get("sectors") or []:
        if name and s.get("name") == name:
            return {"rank": s["rank"], "score": s["score"], "name": name}
    return {"score": 0}


def view(sp, dt, snaps, cfg=None, override=None):
    """{"list": [top-10 sectors], "how": text, "stocks": {CODE: {sector, sub, rank, score, name}}} for the page."""
    cfg = storage.load_json(FILE, {}) if cfg is None else cfg
    override = storage.load_json(sectors.OVERRIDE_FILE, {}) if override is None else override
    out = {}
    for items in (sp, dt):
        for sym in items:
            ss = sectors.sub_sector((snaps or {}).get(sym), override.get(sym))
            if ss:
                out[sym] = {"sector": ss[0], "sub": ss[1], **score(ss[1], cfg)}
    return {"list": cfg.get("sectors") or [], "how": cfg.get("how", ""), "as_of": cfg.get("as_of", ""), "stocks": out}
