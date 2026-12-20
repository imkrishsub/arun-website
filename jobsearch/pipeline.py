"""Run every source for one city, classify, diff against earlier runs, write the report."""

from __future__ import annotations

import datetime as dt
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import classify, report
from .geo import Geocoder
from .http import Http
from .model import Job
from .sources import ba, englishjobs, personio, serper
from .state import JsonCache, State

SOURCES = {"ba": ba.search, "personio": personio.search, "englishjobs": englishjobs.search, "serper": serper.search}
DEFAULT_CONFIG = Path(__file__).with_name("config.json")


@dataclass
class Context:
    http: Http
    geo: Geocoder
    config: dict
    city: str
    city_cfg: dict
    radius: int
    detail_cache: dict
    messages: list[str] = field(default_factory=list)
    quiet: bool = False

    def log(self, msg: str) -> None:
        self.messages.append(msg)
        if not self.quiet:
            print(msg, file=sys.stderr)


def load_config(path: Path | None = None) -> dict:
    return json.loads((path or DEFAULT_CONFIG).read_text(encoding="utf-8"))


def expand(p: str) -> Path:
    return Path(p).expanduser()


def merge(jobs: list[Job]) -> list[Job]:
    """One entry per company+title; prefer full ad text, then the nearest distance."""
    best: dict[str, Job] = {}
    by_url: dict[str, str] = {}
    for j in jobs:
        url = j.url.split("?")[0].rstrip("/")
        key = by_url.setdefault(url, j.key) if url else j.key
        cur = best.get(key)
        if cur is None:
            best[key] = j
            continue
        better = (j.detail == "full", -(j.distance_km or 999)) > (cur.detail == "full", -(cur.distance_km or 999))
        keep, other = (j, cur) if better else (cur, j)
        if other.source not in keep.source.split("+"):
            keep.source = f"{keep.source}+{other.source}"
        best[key] = keep
    return list(best.values())


def run(city: str, *, radius: int | None = None, config: dict | None = None, http: Http | None = None,
        sources: list[str] | None = None, out_dir: Path | None = None, state_dir: Path | None = None,
        now: dt.datetime | None = None, quiet: bool = False) -> tuple[Path, list[Job]]:
    config = config or load_config()
    city_cfg = config.get("cities", {}).get(city, {})
    radius = radius or city_cfg.get("radius_km") or config.get("default_radius_km", 50)
    state_dir = state_dir or expand(config.get("state_dir", "~/.arun-jobsearch"))
    out_dir = out_dir or expand(config.get("output_dir", "."))
    http = http or Http()
    now = now or dt.datetime.now()
    today = now.strftime("%Y-%m-%d")

    details = JsonCache(state_dir / "details.json")
    ctx = Context(http=http, geo=Geocoder(http, state_dir / "geo.json"), config=config, city=city,
                  city_cfg=city_cfg, radius=radius, detail_cache=details, quiet=quiet)

    found: list[Job] = []
    counts: dict[str, int] = {}
    for name in sources or list(SOURCES):
        try:
            got = SOURCES[name](ctx)
        except Exception as e:  # one broken source must not kill the run
            ctx.log(f"{name}: failed: {e!r}")
            got = []
        counts[name] = len(got)
        found += got
    details.save()

    profile = config.get("profile", {})
    jobs = [classify.annotate(j, profile) for j in merge(found)]
    state = State(state_dir, city)
    last_run = state.last_run
    new = state.mark([j.key for j in jobs], today)
    for j in jobs:
        j.is_new = j.key in new
    state.save(today)

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"Job feed - {city}.md"
    path.write_text(report.render(
        jobs, city=city, radius=radius, run_at=now.strftime("%Y-%m-%d %H:%M"), last_run=last_run,
        source_counts=counts, min_fit=config.get("min_fit", 2), related=city_cfg.get("related_note", ""),
        max_rows=config.get("max_rows", 80)),
        encoding="utf-8")
    return path, jobs
