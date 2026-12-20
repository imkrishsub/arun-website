"""Job search pipeline: classifier rules, source parsers and a full offline run."""

import base64
import datetime as dt
import json
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from jobsearch import classify, pipeline, report  # noqa: E402
from jobsearch.http import HttpError  # noqa: E402
from jobsearch.model import Job, norm  # noqa: E402
from jobsearch.sources import ba, englishjobs, personio, serper  # noqa: E402

FIX = REPO_ROOT / "tests" / "fixtures" / "jobsearch"
PROFILE = pipeline.load_config()["profile"]


# --- German requirement ---------------------------------------------------------

LONG_DE = (" Wir bieten Ihnen eine spannende Aufgabe in einem netten Team und die Möglichkeit, sich mit uns "
           "weiterzuentwickeln. Sie arbeiten mit der Buchhaltung und den Kollegen für unsere Kunden bei der "
           "Abwicklung, sowie der Pflege der Daten für das Unternehmen und die Partner.")
LONG_EN = (" You will work with our team and the finance group for our clients and the business with all of "
           "our partners, and you are the person we are looking for with the skills of an analyst.")


@pytest.mark.parametrize("text, expected", [
    ("Sehr gute Deutschkenntnisse in Wort und Schrift, grundlegende Englischkenntnisse wünschenswert", "required"),
    ("Fluent German and English required", "required"),
    ("Business fluent German (C1) is essential", "required"),
    ("Deutsch auf C1-Niveau", "required"),
    ("You communicate fluently in German (min. C1) and English", "required"),
    ("Sie sprechen mind. gute Deutschkenntnisse", "required"),
    ("Kenntnisse im Rechnungswesen, MS Office und fließendes Deutsch", "required"),
    ("At least C1 level in German and the ability to coach team members", "required"),
    ("Fließende Deutsch- und Englischkenntnisse. Experience in Germany preferred", "required"),
    ("Fluent in written and spoken English and German (additional foreign language skills advantageous)", "required"),
    ("Excellent communication skills in English; German and other languages are an advantage", "optional"),
    ("Good German is a plus", "optional"),
    ("German language skills are not required", "optional"),
    ("Deutschkenntnisse sind von Vorteil", "optional"),
    ("Fluent German required. German is a plus for the second role.", "unclear"),
    ("Kenntnisse im deutschen Steuerrecht sind von Vorteil." + LONG_DE, "likely"),
    ("Experience with German GAAP and HGB." + LONG_EN, "not_mentioned"),
    ("Short", "unclear"),
])
def test_german_requirement(text, expected):
    assert classify.german_requirement(text)[0] == expected


def test_german_level_extracted():
    assert classify.german_requirement("German at C1 level required")[1] == "C1"
    assert classify.german_requirement("Deutschkenntnisse (B2) erforderlich")[1] == "B2"


def test_title_only_listings():
    assert classify.german_requirement("", "Kreditorenbuchhalter (m/w/d)")[0] == "likely"
    assert classify.german_requirement("", "Accounting Assistant", english_ad=True)[0] == "not_mentioned"
    assert classify.german_requirement("", "Accounting Assistant")[0] == "unclear"


# --- Flags and fit --------------------------------------------------------------

def _job(**kw):
    base = dict(source="ba", source_id="1", title="Accounts Payable Specialist", company="Muster GmbH",
                location="Aachen", description="Reconciliation of vendor accounts." + LONG_EN)
    base.update(kw)
    return classify.annotate(Job(**base), PROFILE)


def test_flags():
    assert "temp-agency" in _job(description="Im Rahmen der Arbeitnehmerüberlassung suchen wir").flags
    assert "recruiter" in _job(company="DIS AG Germany").flags
    assert "abroad" in _job(location="Sevenum").flags
    assert "check-workplace" in _job(description="Based at our HQ in Venlo." + LONG_EN).flags
    assert "senior" in _job(title="Senior Accountant").flags
    assert "senior" in _job(title="Team Leader Customer Operations").flags
    assert "student" in _job(title="Werkstudent Buchhaltung").flags
    assert "snippet-only" in _job(detail="snippet").flags
    assert _job().flags == []


def test_fit_prefers_finance_ops_titles():
    ops = _job(title="Reconciliation Analyst Securities Settlement")
    dev = _job(title="Software Engineer Payments")
    assert ops.fit > dev.fit
    assert dev.fit < 3


def test_norm_strips_gender_and_legal_form():
    assert norm("Accountant (m/w/d)") == norm("Accountant (all genders)") == "accountant"
    assert norm("aixigo AG") == "aixigo"


# --- Source parsers ---------------------------------------------------------------

def test_ba_parse_search():
    jobs = ba.parse_search(json.loads((FIX / "ba_search.json").read_text()))
    assert len(jobs) == 4
    j = jobs[0]
    assert j.source == "ba" and j.title.startswith("Accounts Payable") and j.distance_km == 16
    assert j.url.startswith("http") and j.detail == "snippet"


def test_ba_worth_detail_skips_agencies_and_off_profile():
    assert not ba.worth_detail(Job("ba", "1", "Accounts Payable Specialist", "DIS AG"), PROFILE)
    assert not ba.worth_detail(Job("ba", "1", "Senior Accountant", "X GmbH"), PROFILE)
    assert not ba.worth_detail(Job("ba", "1", "Lagerhelfer", "X GmbH"), PROFILE)
    assert ba.worth_detail(Job("ba", "1", "Kreditorenbuchhalter (m/w/d)", "X GmbH"), PROFILE)


def test_personio_parse_feed():
    jobs = personio.parse_feed((FIX / "personio_aixigo.xml").read_text(), "aixigo-ag", "aixigo AG")
    titles = {j.title for j in jobs}
    assert titles == {"Business Analyst (m/f/d)", "Unsolicited Application (m/f/d)"}
    un = next(j for j in jobs if j.title.startswith("Unsolicited"))
    assert "Aachen" in un.location and "Paris" in un.location
    assert un.url == "https://aixigo-ag.jobs.personio.de/job/2428051?language=en"
    assert "<" not in un.description and len(un.description) > 200


def test_englishjobs_parse_listing():
    jobs = englishjobs.parse_listing((FIX / "englishjobs.html").read_text())
    assert [j.company for j in jobs] == ["TK Elevator GmbH", "Birkenstock Group B.V. & Co. KG", "METRO AG"]
    assert jobs[1].location == "Köln"
    assert jobs[1].url == "https://englishjobs.de/clickout/044d68f2c7d51f20"
    assert jobs[0].detail == "snippet" and jobs[0].description


def test_englishjobs_pages():
    cfg = {"region": "nordrhein-westfalen", "categories": ["accounting"]}
    assert englishjobs.pages(cfg, {"englishjobs_cities": ["aachen"]}) == ["/in/aachen", "/in/nordrhein-westfalen/accounting"]


def test_serper_helpers():
    assert serper.company_from("Business Analyst (m/f/d) | Jobs at Karriere bei aixigo", "x") == "Karriere bei aixigo"
    assert serper.company_from("Accountant", "https://german-airways.jobs.personio.de/job/1") == "German Airways"
    assert serper.clean_title("Accountant (m/f/d) | Jobs at X") == "Accountant (m/f/d)"


# --- Full offline run ---------------------------------------------------------------

AACHEN, BAESWEILER, KOELN = [50.776, 6.084], [50.902, 6.188], [50.938, 6.957]
COORDS = {"Baesweiler": BAESWEILER, "Aachen": AACHEN, "Köln": KOELN, "Düsseldorf": [51.227, 6.773],
          "Hybrid": None, "Frankfurt": [50.110, 8.682], "Paris": None}


class FakeHttp:
    """Answers the URLs the pipeline asks for from fixtures; anything else fails like a dead link."""

    def __init__(self):
        self.calls = []
        detail = {"stellenangebotsBeschreibung": "Abstimmung der Kreditorenkonten. Sehr gute Deutschkenntnisse." + LONG_DE}
        self.details = {base64.b64encode(r.encode()).decode(): detail for r in (
            "12288-5022502618-S", "12633-621b238b_JB5216349-S", "12288-5021985487-S", "12288-5022075592-S")}

    def _route(self, url):
        self.calls.append(url)
        if "jobdetails/" in url:
            return json.dumps(self.details[url.rsplit("/", 1)[1]])
        if "/pc/v6/jobs" in url:
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(url).query)
            if q.get("was") == ["x"]:  # geocoding probe
                c = COORDS.get(q["wo"][0])
                return json.dumps({"woOutput": {"koordinaten": [{"lat": c[0], "lon": c[1]}] if c else []}})
            if q["was"] == ["Accounts Payable"] and q["page"] == ["1"]:
                return (FIX / "ba_search.json").read_text()
            return json.dumps({"ergebnisliste": []})
        if url.startswith("https://aixigo-ag.jobs.personio.de/xml"):
            return (FIX / "personio_aixigo.xml").read_text()
        if url == "https://englishjobs.de/in/aachen":
            return (FIX / "englishjobs.html").read_text()
        if "englishjobs.de" in url:
            return "<html></html>"
        raise HttpError(url)

    def get(self, url, headers=None):
        return self._route(url)

    def get_json(self, url, headers=None):
        return json.loads(self._route(url))

    def post_json(self, url, payload, headers=None):
        raise HttpError(url)

    def redirect_target(self, url):
        return ""


def _config():
    cfg = pipeline.load_config()
    cfg["cities"] = {"Baesweiler": {"radius_km": 100, "englishjobs_cities": ["aachen"]}}
    cfg["ba"]["queries"] = ["Accounts Payable", "Kreditorenbuchhaltung"]
    cfg["englishjobs"]["categories"] = []
    cfg["watchlist"] = [{"name": "aixigo AG", "personio": "aixigo-ag"}]
    return cfg


def test_full_run_offline(tmp_path, monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    http = FakeHttp()
    kw = dict(config=_config(), http=http, out_dir=tmp_path / "out", state_dir=tmp_path / "state", quiet=True)
    path, jobs = pipeline.run("Baesweiler", now=dt.datetime(2026, 12, 20, 9, 0), **kw)

    text = path.read_text()
    assert path.name == "Job feed - Baesweiler.md"
    assert text.startswith("---\ntags: [arun, jobsearch, job-feed]")
    assert "# Job feed: Baesweiler (100 km)" in text
    assert "Unsolicited Application" in text
    # DIS AG ads are agency postings: never fetched in full, flagged as recruiter
    assert not any("jobdetails" in c for c in http.calls)
    assert all("recruiter" in j.flags for j in jobs if j.source == "ba")
    # Senior/expert englishjobs listings are left out, not shortlisted
    assert all(report.bucket(j, 3) == "senior" for j in jobs if j.source == "englishjobs")
    # Köln is ~55 km from Baesweiler
    assert next(j for j in jobs if j.company.startswith("Birkenstock")).distance_km == pytest.approx(55, abs=3)
    assert all(j.is_new for j in jobs)

    # Second run: nothing is new, detail and geo caches are reused
    path2, jobs2 = pipeline.run("Baesweiler", now=dt.datetime(2026, 12, 21, 9, 0), **kw)
    assert not any(j.is_new for j in jobs2)
    assert "0 new since the last run (2026-12-20)" in path2.read_text()


def test_broken_source_does_not_stop_run(tmp_path, monkeypatch):
    monkeypatch.setitem(pipeline.SOURCES, "englishjobs", lambda ctx: 1 / 0)
    path, _ = pipeline.run("Baesweiler", config=_config(), http=FakeHttp(), out_dir=tmp_path,
                           state_dir=tmp_path / "s", sources=["englishjobs", "personio"], quiet=True)
    assert "englishjobs 0" in path.read_text()


def test_merge_prefers_full_text_and_combines_sources():
    a = Job("englishjobs", "1", "Accountant (m/f/d)", "Muster GmbH", detail="snippet", distance_km=20)
    b = Job("ba", "2", "Accountant (m/w/d)", "Muster", description="full", distance_km=20)
    merged = pipeline.merge([a, b])
    assert len(merged) == 1 and merged[0].source == "ba+englishjobs"


def test_merge_same_url_different_company_names():
    u = "https://aixigo-ag.jobs.personio.de/job/2428051?language=en"
    a = Job("personio", "1", "Unsolicited Application (m/f/d)", "aixigo AG", url=u)
    b = Job("serper", u, "Unsolicited Application (m/f/d)", "Karriere bei aixigo", url=u, detail="snippet")
    assert len(pipeline.merge([a, b])) == 1


def test_report_buckets():
    mk = lambda **kw: _job(**kw)  # noqa: E731
    assert report.bucket(mk(), 3) == "shortlist"
    assert report.bucket(mk(description="Fließende Deutschkenntnisse erforderlich."), 3) == "german"
    assert report.bucket(mk(detail="snippet", description="", source="englishjobs"), 3) == "check"
    assert report.bucket(mk(title="Lagerhelfer", description=LONG_EN), 3) == "low-fit"


def test_cli_rejects_unknown_source(capsys):
    from jobsearch.__main__ import main
    with pytest.raises(SystemExit):
        main(["run", "--city", "X", "--sources", "nope"])
    assert "unknown source" in capsys.readouterr().err


def test_report_caps_german_section():
    jobs = [_job(source_id=str(i), title=f"Kreditorenbuchhalter {i}", description="Fließende Deutschkenntnisse.")
            for i in range(5)]
    text = report.render(jobs, city="X", radius=10, run_at="2026-12-20 09:00", last_run="",
                         source_counts={"ba": 5}, min_fit=3, max_rows=2)
    assert "## German required (5)" in text
    assert "3 more not listed" in text


def test_ba_titles_unescaped():
    data = {"ergebnisliste": [{"referenznummer": "1", "stellenangebotsTitel": "Debitoren &amp; Kreditoren",
                               "firma": "A &amp; B GmbH"}]}
    j = ba.parse_search(data)[0]
    assert j.title == "Debitoren & Kreditoren" and j.company == "A & B GmbH"
