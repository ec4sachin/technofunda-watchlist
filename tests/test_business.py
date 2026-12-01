"""Business Overview box: Screener "About" text, sunrise-sector score, read-once of the About text."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from bs4 import BeautifulSoup
import fundamentals as fx
import sunrise
import main
import storage

CFG = {"sectors": [{"rank": 1, "score": 10, "name": "Power"}, {"rank": 5, "score": 6, "name": "Health"}],
       "map": {"Transformers": "Power", "Hospitals": "Health"}}


def test_about_text():
    html = ('<div class="company-profile"><div class="sub show-more-box about"><p>X makes <b>transformers</b>[1] </p></div>'
            '<div class="sub commentary always-show-more-box"><p><strong>Business Overview:</strong><sup>[1]</sup> Leader in power [2].</p></div></div>')
    assert fx._about(BeautifulSoup(html, "lxml")) == "X makes transformers Business Overview: Leader in power."
    assert fx._about(BeautifulSoup("<p>none</p>", "lxml")) == ""


def test_scores():
    assert sunrise.score("Transformers", CFG) == {"rank": 1, "score": 10, "name": "Power", "by": "sub"}
    assert sunrise.score("Hospitals", CFG)["score"] == 6
    assert sunrise.score("Cotton yarn", CFG) == {"score": 0}
    cfg = {**CFG, "sector_default": {"Health care": "Health"}, "company": {"X": ["Power", "sells to grid"]}}
    assert sunrise.score("New sub", cfg, "Health care")["by"] == "sector"
    assert sunrise.score("Hospitals", cfg, "", "X") == {"rank": 1, "score": 10, "name": "Power", "by": "company", "why": "sells to grid"}
    v = sunrise.view({"A": {}}, {"B": {}}, {"A": {}, "B": {"sector_path": ["", "Health", "", "Hospitals"]}},
                     cfg=CFG, override={"A": ["Electrical", "Transformers"]})
    assert v["stocks"]["A"]["score"] == 10 and v["stocks"]["B"]["sub"] == "Hospitals" and v["stocks"]["B"]["rank"] == 5


def test_real_file_maps_known_subsectors():
    cfg = storage.load_json(sunrise.FILE, {})
    n, names = len(cfg["sectors"]), {s["name"] for s in cfg["sectors"]}
    assert [s["rank"] for s in cfg["sectors"]] == list(range(1, n + 1)) and cfg["sectors"][0]["score"] == 10
    assert [s["score"] for s in cfg["sectors"]] == [round(10 * (n + 1 - r) / n, 1) for r in range(1, n + 1)]
    subs = {v[1] for v in storage.load_json("subsectors.json", {}).values()}
    # sub-sectors made by the robot for new stocks may be missing until the next re-rank: they use sector_default
    assert len(subs - set(cfg["map"])) <= 5, subs - set(cfg["map"])
    assert set(cfg["map"].values()) | set(cfg["sector_default"].values()) | {v[0] for v in cfg["company"].values()} <= names


def test_read_about_once():
    real, asked = fx.fetch_metrics, []
    fx.fetch_metrics = lambda code, *a, **k: (asked.append(code), {"about": "text " + code} if code != "C" else {"pe": 1})[1]
    try:
        snaps = {"A": {}, "B": {"about": "x"}, "C": {}}
        main.read_about({"A": {}, "B": {}}, {"C": {}}, snaps)
        assert asked == ["A", "C"] and snaps["A"]["about"] == "text A" and snaps["C"]["about"] == ""
        main.read_about({"A": {}, "B": {}}, {"C": {}}, snaps)
        assert asked == ["A", "C"]
    finally:
        fx.fetch_metrics = real


def test_sunrise_marks():
    cfg = {"extra_rules": {"sunrise_bands": [[7, 2], [4.0001, 1], [0.0001, 0.5]]}, "auto_marks": {"sunrise": 2}}
    assert [sunrise.marks(x, cfg) for x in (10, 7, 6.9, 4.1, 4, 0.3, 0)] == [2, 2, 1, 1, 0.5, 0.5, 0]
    got, out_of, items = fx.score({"sunrise_score": 5.5}, cfg, extra=True)
    assert (got, out_of, items[-1][0]) == (1, 2, "Sunrise sector")
    assert fx.score({}, cfg, extra=True)[1] == 0                    # sector not known: mark left out
    import yaml
    rc = yaml.safe_load(open(os.path.join(os.path.dirname(__file__), "..", "config", "rules.yaml")))
    assert rc["full_marks"] == 13 and rc["monthly_pass"] == 5.9 and rc["auto_marks"]["sunrise"] == 2


def test_signal_order():
    import strategy as stg
    stg.SUNRISE = {"A": 3.1, "B": 9.7}
    sig = sorted([(-stg.SUNRISE.get(s, -1), 0.5 if s == "B" else 0.1, s, 1) for s in ("A", "B", "C")])
    assert [x[2] for x in sig] == ["B", "A", "C"]                  # higher sector score first, then the old rank
    stg.SUNRISE = {}


def test_expected_quarterly_ratios():
    li = lambda n, v: f'<li><span class="name">{n}</span><span class="nowrap value">₹ <span class="number">{v}</span> Cr.</span></li>'
    html = '<ul id="top-ratios">' + li("Stock P/E", "25.1") + li("Expected quarterly sales", "120.5") + \
           li("Expected quarterly net profit", "14.2") + li("Expected quarterly EPS", "6.10") + \
           li("Expected quarterly operating profit", "21.0") + li("Expected quarterly sales growth", "18.4") + "</ul>"
    m = fx.parse_company_page(html)
    assert (m["pe"], m["exq_sales"], m["exq_profit"], m["exq_eps"], m["exq_op"], m["exq_sales_g"]) == (25.1, 120.5, 14.2, 6.1, 21.0, 18.4)
    short = '<ul id="top-ratios">' + li("Exp Qtr Sales Var", "146") + li("Exp Qtr NP", "123") + li("Exp Qtr EPS", "39.8") + \
            li("Exp Qtr Sales", "683") + li("Exp Qtr OP", "159") + "</ul>"
    m2 = fx.parse_company_page(short)
    assert (m2["exq_sales_g"], m2["exq_profit"], m2["exq_eps"], m2["exq_sales"], m2["exq_op"]) == (146, 123, 39.8, 683, 159)
    snap = fx.snapshot(m)
    assert snap["exq_sales"] == 120.5 and snap["exq_eps"] == 6.1


if __name__ == "__main__":
    test_expected_quarterly_ratios(); test_sunrise_marks(); test_signal_order()
    test_about_text(); test_scores(); test_real_file_maps_known_subsectors(); test_read_about_once()
    print("Business overview OK")
