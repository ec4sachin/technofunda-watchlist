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
    assert sunrise.score("Transformers", CFG) == {"rank": 1, "score": 10, "name": "Power"}
    assert sunrise.score("Hospitals", CFG)["score"] == 6
    assert sunrise.score("Cotton yarn", CFG) == {"score": 0}
    v = sunrise.view({"A": {}}, {"B": {}}, {"A": {}, "B": {"sector_path": ["", "Health", "", "Hospitals"]}},
                     cfg=CFG, override={"A": ["Electrical", "Transformers"]})
    assert v["stocks"]["A"]["score"] == 10 and v["stocks"]["B"]["sub"] == "Hospitals" and v["stocks"]["B"]["rank"] == 5


def test_real_file_maps_known_subsectors():
    cfg = storage.load_json(sunrise.FILE, {})
    assert len(cfg["sectors"]) == 10 and [s["score"] for s in cfg["sectors"]] == list(range(10, 0, -1))
    subs = {v[1] for v in storage.load_json("subsectors.json", {}).values()}
    assert set(cfg["map"]) <= subs and set(cfg["map"].values()) <= {s["name"] for s in cfg["sectors"]}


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


if __name__ == "__main__":
    test_about_text(); test_scores(); test_real_file_maps_known_subsectors(); test_read_about_once()
    print("Business overview OK")
