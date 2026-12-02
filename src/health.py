"""Morning health check on Telegram (2 Dec 2026): Mon-Fri, sent by the first price-alert run after 9:00 AM India time.
One message: are all the jobs of the Tasks tab done on time, which ones are late, and how far the backlogs are."""
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone

import storage
import tasks

IST = timezone(timedelta(hours=5, minutes=30))
REPO = os.getenv("GITHUB_REPOSITORY", "ec4sachin/technofunda-watchlist")


def _api(path):
    req = urllib.request.Request("https://api.github.com/repos/" + REPO + path,
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "watchlist-health"})
    if os.getenv("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def _t(v):
    if not v:
        return None
    try:
        if len(v) == 10:
            return datetime.fromisoformat(v + "T12:00:00+05:30")
        return datetime.fromisoformat(v.replace("Z", "+00:00")).astimezone(IST)
    except ValueError:
        return None


def status(t, now, live):
    """("ok" | "late" | "wait" | "skip", text) for one task of tasks.build()."""
    L = live.get(t["id"]) or {}
    last = max([d for d in (_t(t.get("last")), L.get("last")) if d], default=None)
    if t.get("market"):
        return "skip", ""                                     # this message IS sent by the alert robot
    if t.get("login"):
        g = t["login"]
        return ("ok", "") if g.get("ok") else ("late", "Screener login key is not working – renew it (Tasks tab)")
    if L.get("running"):
        return "ok", ""
    if L.get("failed"):
        return "late", "last run FAILED – tap ▶ Run now in the Tasks tab"
    if t.get("once"):
        due = _t(t["once"])
        if L.get("found"):
            return "ok", ""
        return ("late", "one-time job not done") if now > due + timedelta(hours=36) else ("skip", "")
    if t.get("monthly"):
        if str(t.get("last") or "")[:7] == now.strftime("%Y-%m"):
            return "ok", ""
        return ("late", "not done this month") if now.day >= 2 else ("wait", "due today")
    if t["id"] == "robot":
        today7 = now.replace(hour=7, minute=0, second=0, microsecond=0)
        if last and last >= today7:
            return "ok", ""
        return "wait", "today's 7 AM run has not started yet (GitHub late) – the watchdog starts it at 10:23 AM"
    if t["id"] == "catalyst":
        if now.isoweekday() not in (2, 3, 4, 5, 6):
            return "ok", ""
        today6 = now.replace(hour=6, minute=0, second=0, microsecond=0)
        return ("ok", "") if last and last >= today6 else ("wait", "today's Claude update has not saved yet – the watchdog restarts it at 10:23 AM")
    if t["id"] in ("results", "about", "screener_exp"):
        return "skip", ""                                     # part of the robot run (counted there)
    if not last:
        return "wait", "not done yet"
    return ("ok", "") if (now - last).total_seconds() / 3600 <= t.get("every_h", 30) else ("late", f"last done {last:%d %b}")


def live_info(T):
    live = {}
    for t in T:
        try:
            if t.get("gh_wf") and not t.get("market"):
                runs = _api(f"/actions/workflows/{t['gh_wf']}/runs?per_page=5").get("workflow_runs") or []
                if runs:
                    r0 = runs[0]
                    done = next((r for r in runs if r["status"] == "completed" and r["conclusion"] == "success"), None)
                    live[t["id"]] = {"running": r0["status"] != "completed",
                                     "failed": r0["status"] == "completed" and r0["conclusion"] == "failure",
                                     "last": _t(done["created_at"]) if done else None}
            if t.get("gh_path"):
                cs = _api(f"/commits?path={t['gh_path']}&per_page=30")
                c = next((x for x in cs if not t.get("gh_msg") or t["gh_msg"].lower() in x["commit"]["message"].lower()), None)
                if c:
                    live[t["id"]] = {"last": _t(c["commit"]["committer"]["date"]), "found": True}
        except Exception:
            pass
    return live


def message(now=None):
    now = now or datetime.now(IST)
    sp, dt = storage.load_list("SP"), storage.load_list("DT")
    snaps = storage.load_json("fundamentals.json", {})
    T = tasks.build(sp, dt, snaps)
    live = live_info(T)
    ok, bad, wait = [], [], []
    for t in T:
        s, why = status(t, now, live)
        (ok if s == "ok" else bad if s == "late" else wait if s == "wait" else []).append((t["name"], why))
    lines = [f"🩺 <b>Morning check – {now:%a %d %b}</b>"]
    if not bad and not wait:
        lines.append(f"✅ All {len(ok)} jobs OK – your data is up to date.")
    else:
        lines.append(f"✅ {len(ok)} OK" + (f" · ⏳ {len(wait)} waiting" if wait else "") + (f" · ⚠ {len(bad)} late" if bad else ""))
        lines += [f"⚠ <b>{n}</b>: {w}" for n, w in bad] + [f"⏳ <b>{n}</b>: {w}" for n, w in wait]
    prog = []
    for t in T:
        for p in (t.get("progress") if isinstance(t.get("progress"), list) else [t["progress"]] if t.get("progress") else []):
            if p["total"] and p["done"] < 0.98 * p["total"]:
                what = p["label"] if isinstance(t.get("progress"), list) else t["name"]
                prog.append(f"{what} {p['done']}/{p['total']}")
    if prog:
        lines.append("📈 Still filling: " + " · ".join(prog))
    lines.append("Details: dashboard → Tasks tab")
    return "\n".join(lines)


def due(store, now=None):
    """Send once per weekday, from the first alert run at or after 9:00 AM."""
    now = now or datetime.now(IST)
    return now.weekday() < 5 and now.hour * 60 + now.minute >= 9 * 60 and store.get("health_sent") != now.strftime("%Y-%m-%d")
