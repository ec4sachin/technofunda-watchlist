"""Tasks tab (1 Dec 2026): every job that keeps the watchlist data up to date, how often it runs, when it was last done,
and how far each job's backlog is (e.g. structural notes 120 of 275 stocks).

The robot fills "last" from its own saved data each run; the page then checks GitHub live (latest workflow run, latest
commit of a data file) and works out the status against the clock: Done / Running / Late / Failed / Pending.

  every_h   the job is LATE when the last done time is older than this many hours
  gh_wf     GitHub workflow file: the page reads its latest run (time, running, success / failure)
  gh_path   data file: the page reads its latest commit time (optional gh_msg = words the commit message must contain)
  monthly   due once a month (on or after the 1st): late when this month's date is missing after the 2nd
  once      one-time job on this date: pending until done, late a day after
"""
import storage

QUARTER_H = 95 * 24


def _pct(done, total, label):
    return {"done": done, "total": total, "label": label}


def build(sp, dt, snaps, state=None, cat=None, sun=None, robust=None, universe=None, index_test=None):
    state = storage.load_state() if state is None else state
    cat = storage.load_json("catalysts.json", {}) if cat is None else cat
    sun = storage.load_json("sunrise_sectors.json", {}) if sun is None else sun
    robust = storage.load_json("robust_test.json", {}) if robust is None else robust
    universe = storage.load_json("universe_backtest.json", {}) if universe is None else universe
    listed = list(sp) + list(dt)
    n = len(listed)
    snaps = snaps or {}
    have = lambda f: sum(1 for s in listed if f(snaps.get(s) or {}))
    notes = [cat.get(s) or {} for s in listed]
    login = state.get("screener_login") or {}
    T = []
    DAILY = {"wf": "watchlist.yml", "inputs": {"mode": "daily"}}
    AUTO = {"wf": "watchlist.yml", "inputs": {"mode": "auto"}}    # does the monthly review only if this month's is missing

    def add(**k):
        # how to do it by hand when it did not run by itself ("Run now" button / what to tell Claude)
        if k["id"] in ("robot", "results", "about", "screener_exp", "universe", "robust"):
            k["run"] = DAILY
        elif k["id"] in ("monthly", "papercheck"):
            k["run"] = AUTO
        elif k["id"] == "feedback":
            k["run"] = {"wf": "feedback.yml", "inputs": {}}
        elif k["id"] == "charts":
            k["run"] = {"wf": "watchlist.yml", "inputs": {"mode": "charts"}}
        elif k["id"] == "alerts":
            k["run"] = {"wf": "alerts.yml", "inputs": {}}
        elif k["id"] == "catalyst":
            k["ask"] = "run the catalyst daily update now"
        elif k["id"] == "rerank":
            k["ask"] = "re-rank the sunrise sectors now"
        elif k["id"] == "companycheck":
            k["ask"] = "run the sunrise company check now"
        elif k["id"] == "login":
            k["ask"] = "my Screener login key stopped working"
        T.append(k)

    # ---------------------------------------------------------------- every 15 minutes
    add(id="alerts", group="Every 15 minutes", name="Price alerts on Telegram", who="Robot (GitHub)",
        when="Every 15 min, Mon–Fri 8:37 AM – 4:22 PM", what="Checks your price alerts and sends Telegram messages.",
        gh_wf="alerts.yml", market=True, every_h=1, nxt="every15")
    # ---------------------------------------------------------------- daily
    add(id="robot", group="Daily", name="Watchlist robot (daily run)", who="Robot (GitHub)", when="Every day 7:00 AM (GitHub can start it late)",
        what="New stocks from emails, marks, SP ↔ DT by 200 EMA, paper trading, charts, Sector Rotation, dashboard.",
        last=state.get("last_run", ""), gh_wf="watchlist.yml", every_h=30, nxt="daily 07:00")
    add(id="charts", group="Daily", name="Chart update (same day)", who="Google timer → Robot (GitHub)", when="Mon–Fri 3:40 PM",
        what="Today's candle, price and 200 EMA for every SP, DT and MR stock, and the dashboard. No list moves or messages "
             "(those stay with the 7 AM run).", last=state.get("last_charts", ""), every_h=80, nxt="dow 1-5 15:40")
    add(id="results", group="Daily", name="New quarterly results from Screener", who="Robot (GitHub)", when="Every daily run, 40 stocks",
        what="Reads the Screener page again when a newer quarter may be out (marks, numbers, expected numbers).",
        last=state.get("last_run", ""), every_h=30, nxt="daily 07:00",
        progress=_pct(have(lambda x: bool(x.get("quarters"))), n, "stocks with quarterly results"))
    add(id="about", group="Daily", name="Business Overview text", who="Robot (GitHub)", when="60 stocks a daily run until all done, then refreshed weekly",
        what="Company description (About + Key Points) for the Business box.", last=state.get("last_run", ""), every_h=30, nxt="daily 07:00",
        progress=_pct(have(lambda x: "about" in x), n, "stocks read"))
    add(id="screener_exp", group="Daily", name="Screener expected quarterly numbers", who="Robot (GitHub) with your Screener login",
        when="Every daily run, 60 stocks until all done; again after new results",
        what="Exp Qtr Sales / Sales Var / NP / OP / EPS for Next Quarter Expected Numbers.", last=state.get("last_run", ""), every_h=30, nxt="daily 07:00",
        progress=_pct(have(lambda x: bool(x.get("exq_read"))), n, "stocks read"))
    add(id="catalyst", group="Daily", name="Catalyst daily update", who="Claude (scheduled task)", when="Every day 6:00 AM and 3:40 PM",
        what="News + new results in catalyst notes, 50 structural-change notes, 15 next-quarter forecasts and 40 catalyst "
             "checklists (dated catalysts with ₹ size, guidance history, negatives, smart money) a run.",
        gh_path="data/catalysts.json", gh_msg="Catalyst notes", every_h=20, nxt="times 06:00,15:40",
        progress=[_pct(sum(1 for k in notes if k.get("text")), n, "catalyst notes"),
                  _pct(sum(1 for k in notes if k.get("structural")), n, "structural changes"),
                  _pct(sum(1 for k in notes if k.get("nextq")), n, "Claude next-quarter forecasts"),
                  _pct(sum(1 for k in notes if k.get("cx")), n, "catalyst checklists")])
    # ---------------------------------------------------------------- weekly
    _mg = storage.load_json("management.json", {}) or {}
    _mq = (storage.load_json("mgmt_queue.json", {}) or {}).get("count")
    add(id="mgmtnotes", group="Daily", name="Management notes", who="Claude (scheduled task)", when="Every day 1:13 PM and 9:13 PM",
        what="Collects management checklist facts (pledge, selling, related-party deals, promises kept, past companies...) for 25 stocks "
             "a run; the robot turns them into the management score.",
        gh_path="data/management.json", gh_msg="Management notes", every_h=14, nxt="times 13:13,21:13",
        progress=[_pct(sum(1 for v in _mg.values() if isinstance(v, dict) and v.get("facts")), n, "management checklists")] if n else None)
    _bz = storage.load_json("business.json", {}) or {}
    add(id="biznotes", group="Daily", name="Business notes", who="Claude (scheduled task)", when="Every day 11:37 AM and 7:37 PM",
        what="Fresh business overview, revenue mix, sunrise exposure %, moat, runway, customers and risks for 25 stocks a run; "
             "the robot turns them into the business quality score.",
        gh_path="data/business.json", gh_msg="Business notes", every_h=14, nxt="times 11:37,19:37",
        progress=[_pct(sum(1 for v in _bz.values() if isinstance(v, dict) and v.get("facts")), n, "business checklists")] if n else None)
    add(id="universe", group="Weekly", name="Growth-list backtest", who="Robot (GitHub)", when="Weekly (inside the daily run)",
        what="Backtest of your strategies on the growth stock list.", last=universe.get("as_of", ""), every_h=9 * 24, nxt="weekly")
    add(id="robust", group="Weekly", name="Smart Switch fair test", who="Robot (GitHub)", when="Weekly (inside the daily run)",
        what="Checks Smart Switch before real money.", last=robust.get("as_of", ""), every_h=9 * 24, nxt="weekly")
    # ---------------------------------------------------------------- monthly
    add(id="monthly", group="Monthly", name="Monthly review of SP and DT", who="Robot (GitHub)", when="1st of every month",
        what="Marks (pass 5.9/13), profit growth, guidance – removes failing stocks.", last=state.get("last_monthly", ""), monthly=True, nxt="monthly 07:00")
    add(id="papercheck", group="Monthly", name="Paper-trading monthly check", who="Robot (GitHub)", when="1st of every month",
        what="Live paper result vs what the backtest expected.", last=state.get("last_strategy_check", ""), monthly=True, nxt="monthly 07:00")
    # ---------------------------------------------------------------- every 3 months
    import glob, os
    aud = sorted(glob.glob(os.path.join(storage.DATA, "audit_*.md")))
    add(id="audit", group="Weekly", name="Weekly data check", who="Claude (scheduled task)", when="Every Sunday 5:00 PM",
        what="Checks the watchlist data for wrong or made-up numbers (catalyst notes vs Screener and company filings), "
             "corrects them with sources and saves a report (data/audit_<date>.md).",
        last=os.path.basename(aud[-1])[6:16] if aud else "", every_h=8 * 24, nxt="dow 0-0 17:00")
    sl = storage.load_json("subsector_log.json", {}) or {}
    add(id="subcheck", group="Weekly", name="Weekly sub-sector check", who="Claude (scheduled task)", when="Every Sunday 6:17 PM",
        what="Checks that every stock is in the right sub-sector (new and auto-grouped stocks first) and fixes wrong ones, "
             "so Sector Rotation and sunrise scores stay correct.", last=max(sl.values()) if sl else "", every_h=8 * 24,
        nxt="dow 0-0 18:17")
    fbk = storage.load_json("feedback.json", {})
    add(id="feedback", group="Monthly", name="Strategy feedback loop", who="Robot (GitHub)", when="1st of every month – 6:00 PM",
        what="Finds mistakes in each strategy's trades, tests one-step fixes on 10 years, applies a fix only if it passes "
             "strict checks; switches back after 90 days if it did worse.", last=fbk.get("as_of", ""), every_h=33 * 24,
        nxt="months 1,2,3,4,5,6,7,8,9,10,11,12 day 1 18:00")
    add(id="rerank", group="Monthly", name="Sunrise sectors re-rank", who="Claude (scheduled task)",
        when="2nd of every month – 8:00 AM", what="Re-ranks the 29 sectors (sunrise score and marks).",
        last=sun.get("as_of", ""), every_h=33 * 24, nxt="months 1,2,3,4,5,6,7,8,9,10,11,12 day 2 08:00")
    # ---------------------------------------------------------------- one-time / on request / you
    add(id="companycheck", group="One-time", name="Sunrise company check", who="Claude (scheduled task)", when="Sun 6 Dec 2026, 10:43 AM",
        what="Places every stock by what it really sells.", once="2026-12-06", nxt="once 2026-12-06 10:43", gh_path="data/sunrise_sectors.json", gh_msg="– company check")
    add(id="login", group="Your jobs", name="Screener login key", who="You", when="Only when it stops working",
        what="GitHub secret SCREENER_SESSIONID. Renew it (copy sessionid again) after you log out of Screener.",
        login=login, last=login.get("checked", ""))
    return T
