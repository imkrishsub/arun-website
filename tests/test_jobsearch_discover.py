"""Company finder: slug extraction, lead filtering, feed measurement, watchlist edits, offline run."""

import datetime as dt
import json
import pathlib
import sys
from urllib.parse import parse_qs, urlparse

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from jobsearch import discover, pipeline  # noqa: E402
from jobsearch.geo import Geocoder  # noqa: E402
from jobsearch.http import HttpError  # noqa: E402

FIX = REPO_ROOT / "tests" / "fixtures" / "jobsearch"
FEED = (FIX / "personio_aixigo.xml").read_text()
COORDS = {"Baesweiler": [50.902, 6.188], "Aachen": [50.776, 6.084], "Frankfurt": [50.110, 8.682],
          "Köln": [50.938, 6.957]}


class FakeHttp:
    def __init__(self, organic):
        self.organic = organic
        self.posts = 0

    def get(self, url, headers=None):
        if url.startswith("https://aixigo-ag.jobs.personio.de/xml"):
            return FEED
        raise HttpError(url)

    def get_json(self, url, headers=None):
        q = parse_qs(urlparse(url).query)
        c = COORDS.get(q["wo"][0])
        return {"woOutput": {"koordinaten": [{"lat": c[0], "lon": c[1]}] if c else []}}

    def post_json(self, url, payload, headers=None):
        self.posts += 1
        return {"organic": self.organic.get(payload["q"].split(" ")[0], [])}

    def redirect_target(self, url):
        return ""


def test_find_slugs_from_links_and_displayed_links():
    results = [
        {"link": "https://aixigo-ag.jobs.personio.de/job/2428051?language=en"},
        {"link": "https://www.google.com/goto?url=x", "displayedLink": "https://voltfang.jobs.personio.de › job"},
        {"link": "https://example.com/careers"},
    ]
    assert discover.find_slugs(results, FakeHttp({})) == ["aixigo-ag", "voltfang"]


def test_leads_drop_job_boards_and_social_sites():
    results = [
        {"link": "https://www.linkedin.com/company/x", "title": "X"},
        {"link": "https://www.kununu.com/de/x", "title": "X"},
        {"link": "https://example.org/report.pdf", "title": "PDF"},
        {"link": "https://www.bonsenreuling.nl/de/ueber-uns", "title": "Über uns", "snippet": "niederländisches"},
    ]
    leads = discover.leads_from(results, "Dutch-owned")
    assert [lead.domain for lead in leads] == ["bonsenreuling.nl"]
    assert leads[0].categories == {"Dutch-owned"}


def test_measure_counts_only_nearby_ads(tmp_path):
    http = FakeHttp({})
    board = discover.Board("aixigo-ag")
    profile = pipeline.load_config()["profile"]
    discover.measure(board, http, Geocoder(http, tmp_path / "geo.json"), "Baesweiler", profile, radius=100)
    assert board.name == "aixigo AG"
    assert board.jobs == 2 and board.english == 2
    assert board.km == pytest.approx(17, abs=2)
    assert board.offices == "Aachen"
    assert board.fit == 1 and board.german_ok == 1  # the unsolicited application


def test_watch_adds_once(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"watchlist": [{"name": "cylib GmbH", "personio": "cylib-gmbh"}]}))
    assert discover.watch(cfg, "aixigo-ag", http=FakeHttp({})) == "aixigo AG"
    assert discover.watch(cfg, "aixigo-ag", http=FakeHttp({})) == ""
    assert discover.watch(cfg, "cylib-gmbh") == ""
    wl = json.loads(cfg.read_text())["watchlist"]
    assert [w["personio"] for w in wl] == ["cylib-gmbh", "aixigo-ag"]


def test_watch_unknown_slug_fails(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text("{}")
    with pytest.raises(SystemExit):
        discover.watch(cfg, "nope", http=FakeHttp({}))


def _config():
    cfg = pipeline.load_config()
    cfg["cities"] = {"Baesweiler": {"radius_km": 100, "serper_places": ["Aachen"]}}
    cfg["discover"] = {"board_pages": 1, "board_queries": ["site:jobs.personio.de \"{place}\""],
                       "lead_queries": {"Dutch-owned": ["niederländisches Unternehmen \"{place}\""]}}
    cfg["watchlist"] = [{"name": "aixigo AG", "personio": "aixigo-ag"}]
    return cfg


def test_run_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("SERPER_API_KEY", "test")
    http = FakeHttp({
        "site:jobs.personio.de": [{"link": "https://aixigo-ag.jobs.personio.de/job/1"},
                                  {"link": "https://gone.jobs.personio.de/job/2"}],
        "niederländisches": [{"link": "https://www.bonsenreuling.nl/de", "title": "Über uns", "snippet": "NL"}],
    })
    kw = dict(config=_config(), http=http, out_dir=tmp_path / "out", state_dir=tmp_path / "state", log=lambda m: None)
    path, boards, leads = discover.run("Baesweiler", now=dt.datetime(2026, 12, 20, 9, 0), **kw)
    text = path.read_text()
    assert path.name == "Company finder - Baesweiler.md"
    assert "`aixigo-ag`" in text and "| yes |" in text
    assert "feed error" in text  # gone.jobs.personio.de has no feed
    assert "bonsenreuling.nl" in text
    assert all(b.is_new for b in boards) and leads[0].is_new
    assert http.posts == 2

    # Same day again: searches come from the cache, nothing is new
    path, boards, leads = discover.run("Baesweiler", now=dt.datetime(2026, 12, 20, 15, 0), **kw)
    assert http.posts == 2
    assert not any(b.is_new for b in boards) and not leads[0].is_new
    assert "0 new companies since the last run (2026-12-20)" in path.read_text()


def test_run_needs_serper_key(tmp_path, monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        discover.run("Baesweiler", config=_config(), http=FakeHttp({}), state_dir=tmp_path, out_dir=tmp_path)
