"""Does the management score work? (18 Dec 2026)

Like the rank check: at the start of each month every SP / DT / MR stock that has a management score is "bought" at
that day's close (equal money each). The month is closed when the next month starts.
Result per month: average return of high (7+), middle (4-6.5) and low (below 4) management scores vs all scored stocks,
and for each of the 5 parts: stocks in the top half of that part vs the bottom half.
Saved in data/mgmt_check.json. Months of data are needed before it means anything."""
import storage
from mgmt_score import PARTS

FILE = "mgmt_check.json"


def _f(x):
    try:
        v = float(x)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def _r(m):
    return (m["last"] / m["p0"] - 1) * 100 if m.get("p0") and m.get("last") else None


def band(t):
    return "high" if t >= 7 else "mid" if t >= 4 else "low"


def result(p, parts=PARTS):
    ms = p["members"]
    out = {b: _avg([_r(m) for m in ms if band(m["t"]) == b]) for b in ("high", "mid", "low")}
    out["all"] = _avg([_r(m) for m in ms])
    out["n"] = {b: sum(1 for m in ms if band(m["t"]) == b) for b in ("high", "mid", "low")}
    parts = {}
    for k, _, _ in parts:
        vals = sorted(m["p"].get(k) for m in ms if m["p"].get(k) is not None)
        if len(vals) < 6:
            continue
        mid = vals[len(vals) // 2]
        top = [_r(m) for m in ms if (m["p"].get(k) or 0) > mid]
        bot = [_r(m) for m in ms if m["p"].get(k) is not None and m["p"][k] <= mid]
        if top and bot:
            parts[k] = {"top": _avg(top), "bottom": _avg(bot)}
    out["parts"] = parts
    return out


def update(lists, scores, today, data=None, file=FILE, parts=PARTS):
    """Also used for the business score (file="biz_check.json", parts=biz_score.PARTS)."""
    data = storage.load_json(file, {"periods": []}) if data is None else data
    price = {s: _f(r.get("last_close")) for items in lists for s, r in items.items()}
    periods = data.setdefault("periods", [])
    cur = periods[-1] if periods and not periods[-1].get("end") else None
    if cur:
        for m in cur["members"]:
            if price.get(m["s"]):
                m["last"] = price[m["s"]]
        cur["result"] = result(cur, parts)
        if today[:7] > cur["start"][:7]:
            cur["end"] = today
            cur = None
    if cur is None:
        ms = [{"s": s, "t": v["total"], "p": v["parts"], "p0": price[s], "last": price[s]}
              for s, v in scores.items() if v.get("total") is not None and price.get(s)]
        if ms:
            periods.append({"start": today, "members": ms, "result": None})
            periods[-1]["result"] = result(periods[-1], parts)
    closed = [p for p in periods if p.get("end")]
    data["summary"] = {"months": len(closed),
                       "high_beat_low": sum(1 for p in closed if (p["result"]["high"] or 0) > (p["result"]["low"] or 0)),
                       "high_avg": _avg([p["result"]["high"] for p in closed]),
                       "low_avg": _avg([p["result"]["low"] for p in closed]),
                       "all_avg": _avg([p["result"]["all"] for p in closed])}
    data["as_of"] = today
    storage.save_json(file, data)
    return data
