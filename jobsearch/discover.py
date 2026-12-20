"""Company finder: employers near a city worth adding to the job feed's watchlist.

Two parts:
1. Personio boards. Google (via Serper) lists companies whose job pages are
   hosted on jobs.personio.de near the city. Each one has a public job feed, so
   it can be measured: how many ads, how many in English, how many fit Arun's
   profile, how near the nearest office is.
2. Leads. Free-text searches (Dutch-owned, Indian-owned, English as working
   language, tax advisers with international clients...) give pages to read by
   hand. Job boards, social networks and review sites are dropped.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from . import classify
from .geo import Geocoder
from .http import Http, HttpError
from .sources import personio, serper
from .state import JsonCache

API = "https://google.serper.dev/search"
_SLUG = re.compile(r"https?://([a-z0-9-]+)\.jobs\.personio\.(?:de|com)", re.I)
NOISE = re.compile(
    r"(linkedin|xing|facebook|instagram|youtube|reddit|twitter|x\.com|tiktok|kununu|glassdoor|indeed|stepstone|"
    r"monster|jobware|stellenanzeigen|arbeitsagentur|meinestadt|jooble|talent\.com|englishjobs|wikipedia|"
    r"northdata|firmenwissen|gelbeseiten|dasoertliche|11880|cylex|yelp|tripadvisor|google\.|opportunihub|"
    r"internshala|ambitionbox|naukri|zaubacorp|scribd|issuu|personio\.de|join\.com|greenhouse|lever\.co|"
    r"gutefrage|eurofound|archive|eetimes|getbaito|baito)", re.I)


@dataclass
class Board:
    slug: str
    name: str = ""
    jobs: int = 0
    english: int = 0
    fit: int = 0
    german_ok: int = 0          # fitting ads where German is optional or not mentioned
    km: float | None = None
    offices: str = ""
    queries: set[str] = field(default_factory=set)
    error: str = ""
    is_new: bool = False
    watched: bool = False

    @property
    def score(self) -> int:
        return self.german_ok * 5 + self.fit * 3 + self.english - (self.km or 0) // 25


@dataclass
class Lead:
    domain: str
    title: str
    url: str
    snippet: str
    categories: set[str] = field(default_factory=set)
    is_new: bool = False


def _search(http: Http, key: str, q: str, page: int = 1, cache: dict | None = None, today: str = "") -> list[dict]:
    """One Serper query. Results are reused for the rest of the day, so a rerun costs no credits."""
    ck = f"{q}|{page}"
    if cache is not None and cache.get(ck, {}).get("date") == today:
        return cache[ck]["results"]
    payload = {"q": q, "gl": "de", "num": 10}
    if page > 1:
        payload["page"] = page
    try:
        results = http.post_json(API, payload, {"X-API-KEY": key}).get("organic", [])
    except (HttpError, ValueError):
        return []
    if cache is not None:
        cache[ck] = {"date": today, "results": results}
    return results


def find_slugs(results: list[dict], http: Http) -> list[str]:
    out = []
    for r in results:
        link = r.get("link", "")
        if "google.com/goto" in link:
            link = serper.resolve(_Ctx(http), link)
        for text in (link, r.get("displayedLink", "")):
            m = _SLUG.search(text if text.startswith("http") else "https://" + text.replace(" › ", "/"))
            if m:
                out.append(m.group(1).lower())
                break
    return out


class _Ctx:  # the bit of the pipeline context serper.resolve needs
    def __init__(self, http):
        self.http = http


def measure(board: Board, http: Http, geo: Geocoder, city: str, profile: dict, radius: int) -> None:
    """Count the company's ads at offices within the radius (or with no place, e.g. remote)."""
    try:
        jobs = personio.parse_feed(http.get(f"https://{board.slug}.jobs.personio.de/xml?language=en"), board.slug)
    except (HttpError, ET.ParseError) as e:
        board.error = str(e)[:80]
        return
    names = [j.company for j in jobs if len(j.company) > 4 and j.company.lower() not in ("gmbh", "ag", "se")]
    board.name = names[0] if names else board.slug
    km: dict[str, float | None] = {}
    local = []
    for j in jobs:
        offices = [o for o in j.location.split(", ") if o]
        for o in offices:
            if o not in km:
                km[o] = geo.distance(city, o)
        known = [km[o] for o in offices if km[o] is not None]
        if not known or min(known) <= radius:
            local.append(j)
    near = sorted((d, o) for o, d in km.items() if d is not None and d <= radius)
    board.km = near[0][0] if near else (min((d for d in km.values() if d is not None), default=None))
    board.offices = ", ".join(o for _, o in near[:3])
    board.jobs = len(local)
    for j in local:
        classify.annotate(j, profile)
        if classify.ad_language(j.description) == "en":
            board.english += 1
        if j.fit >= 5 and not {"student", "senior"} & set(j.flags):
            board.fit += 1
            if j.german in ("optional", "not_mentioned"):
                board.german_ok += 1


def leads_from(results: list[dict], category: str) -> list[Lead]:
    out = []
    for r in results:
        url = r.get("link", "")
        host = (urlparse(url).hostname or "").removeprefix("www.")
        if not host or NOISE.search(host) or url.lower().endswith(".pdf") or re.search(r"\buni-|\.edu|tuprints|opus", host):
            continue
        out.append(Lead(host, r.get("title", ""), url, r.get("snippet", ""), {category}))
    return out


def run(city: str, *, config: dict, http: Http | None = None, out_dir: Path | None = None,
        state_dir: Path | None = None, now: dt.datetime | None = None, log=print) -> tuple[Path, list[Board], list[Lead]]:
    from .pipeline import expand  # avoid a cycle at import time

    http = http or Http()
    now = now or dt.datetime.now()
    cfg = config.get("discover", {})
    city_cfg = config.get("cities", {}).get(city, {})
    places = city_cfg.get("serper_places") or [city]
    radius = city_cfg.get("radius_km") or config.get("default_radius_km", 50)
    state_dir = state_dir or expand(config.get("state_dir", "~/.arun-jobsearch"))
    out_dir = out_dir or expand(config.get("output_dir", "."))
    key = os.environ.get("SERPER_API_KEY")
    if not key:
        raise SystemExit("SERPER_API_KEY is not set: the company finder needs web search.")
    geo = Geocoder(http, state_dir / "geo.json")
    cache = JsonCache(state_dir / "searches.json")
    today = now.strftime("%Y-%m-%d")

    boards: dict[str, Board] = {}
    for place in places:
        for tpl in cfg.get("board_queries", []):
            q = tpl.format(place=place)
            for page in range(1, cfg.get("board_pages", 2) + 1):
                for slug in find_slugs(_search(http, key, q, page, cache, today), http):
                    boards.setdefault(slug, Board(slug)).queries.add(place)
    leads: dict[str, Lead] = {}
    for category, templates in cfg.get("lead_queries", {}).items():
        for place in places:
            for tpl in templates:
                for lead in leads_from(_search(http, key, tpl.format(place=place), 1, cache, today), category):
                    cur = leads.setdefault(lead.domain, lead)
                    cur.categories |= lead.categories

    cache.save()
    watched = {w.get("personio") for w in config.get("watchlist", [])}
    profile = config.get("profile", {})
    for b in boards.values():
        b.watched = b.slug in watched
        measure(b, http, geo, city, profile, radius)
    kept = [b for b in boards.values() if b.km is None or b.km <= radius]

    state_path = state_dir / f"discover-{re.sub(r'[^a-z0-9äöüß]+', '-', city.lower()).strip('-')}.json"
    seen = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    last_run = seen.get("last_run", "")
    old_boards, old_leads = set(seen.get("boards", [])), set(seen.get("leads", []))
    for b in kept:
        b.is_new = b.slug not in old_boards
    for lead in leads.values():
        lead.is_new = lead.domain not in old_leads
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps({
        "last_run": now.strftime("%Y-%m-%d"),
        "boards": sorted(old_boards | {b.slug for b in kept}),
        "leads": sorted(old_leads | set(leads))}, ensure_ascii=False, indent=0), encoding="utf-8")

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"Company finder - {city}.md"
    path.write_text(render(kept, list(leads.values()), city=city, radius=radius,
                           run_at=now.strftime("%Y-%m-%d %H:%M"), last_run=last_run), encoding="utf-8")
    log(f"discover: {len(kept)} Personio companies within {radius} km, {len(leads)} leads")
    return path, kept, list(leads.values())


def _cell(s: str) -> str:
    return (s or "").replace("|", "/").replace("\n", " ").strip()


def render(boards: list[Board], leads: list[Lead], *, city: str, radius: int, run_at: str, last_run: str) -> str:
    new_b = sum(b.is_new for b in boards)
    lines = [
        "---", "tags: [arun, jobsearch, company-finder]", f"updated: {run_at[:10]}", "---", "",
        f"# Company finder: {city} ({radius} km)", "",
        f"Generated by `make discover CITY={city}` on {run_at}. {new_b} new companies since the last run "
        f"({last_run or 'first run'}).", "",
        "## Companies with a Personio job board", "",
        "Counts cover the company's current ads at offices within the radius. **Fit** = ads matching Arun's profile (not senior, not "
        "student); **No German** = of those, ads where German is optional or not mentioned. Add a company to the "
        "job feed with `python3 -m jobsearch watch <slug>`.", "",
    ]
    if boards:
        lines += ["| | Company | Slug | Ads | English | Fit | No German | km | Nearby offices | Watched |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for b in sorted(boards, key=lambda b: (-b.score, b.km or 999)):
            km = "?" if b.km is None else f"{b.km:.0f}"
            name = f"[{_cell(b.name or b.slug)}](https://{b.slug}.jobs.personio.de/?language=en)"
            lines.append(f"| {'**new**' if b.is_new else ''} | {name} | `{b.slug}` | "
                         f"{b.error and 'feed error' or b.jobs} | {b.english} | {b.fit} | {b.german_ok} | {km} | "
                         f"{_cell(b.offices)} | {'yes' if b.watched else ''} |")
    else:
        lines.append("None this run.")
    lines += ["", "## Leads to read", "",
              "Pages from searches for Dutch- or Indian-owned firms, English as a working language and similar. "
              "Low precision: open the page, and if the company is a fit, find its careers page.", ""]
    if leads:
        lines += ["| | Page | Site | Search | Snippet |", "|---|---|---|---|---|"]
        for lead in sorted(leads, key=lambda x: (not x.is_new, sorted(x.categories), x.domain)):
            lines.append(f"| {'**new**' if lead.is_new else ''} | [{_cell(lead.title)[:80]}]({lead.url}) | "
                         f"{lead.domain} | {', '.join(sorted(lead.categories))} | {_cell(lead.snippet)[:160]} |")
    else:
        lines.append("None this run.")
    return "\n".join(lines + [""])


def watch(config_path: Path, slug: str, name: str = "", http: Http | None = None) -> str:
    """Add a Personio company to the watchlist in the config file; returns the name used."""
    data = json.loads(config_path.read_text(encoding="utf-8"))
    wl = data.setdefault("watchlist", [])
    if any(w.get("personio") == slug for w in wl):
        return ""
    if not name:
        try:
            feed = personio.parse_feed((http or Http()).get(f"https://{slug}.jobs.personio.de/xml?language=en"), slug)
            name = feed[0].company if feed else slug
        except (HttpError, ET.ParseError):
            raise SystemExit(f"No Personio feed for '{slug}'.")
    wl.append({"name": name, "personio": slug})
    config_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return name

