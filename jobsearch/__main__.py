"""CLI:
  python3 -m jobsearch run --city Baesweiler [--radius 100] [--sources ba,personio]
  python3 -m jobsearch discover --city Baesweiler
  python3 -m jobsearch watch <personio-slug> [--name NAME]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import discover
from .pipeline import DEFAULT_CONFIG, SOURCES, load_config, run
from .report import bucket


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jobsearch", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="search all sources for one city and write the report")
    r.add_argument("--city", required=True)
    r.add_argument("--radius", type=int, help="km, straight line (default: from config)")
    r.add_argument("--sources", help=f"comma-separated subset of: {', '.join(SOURCES)}")
    r.add_argument("--config", type=Path, help="config file (default: jobsearch/config.json)")
    r.add_argument("--out", type=Path, help="output folder (default: output_dir in config)")
    r.add_argument("--quiet", action="store_true")
    d = sub.add_parser("discover", help="find companies near a city for the watchlist")
    d.add_argument("--city", required=True)
    d.add_argument("--config", type=Path)
    d.add_argument("--out", type=Path)
    w = sub.add_parser("watch", help="add a Personio company to the watchlist")
    w.add_argument("slug", help="the part before .jobs.personio.de")
    w.add_argument("--name", default="")
    w.add_argument("--config", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "watch":
        name = discover.watch(a.config or DEFAULT_CONFIG, a.slug.lower(), a.name)
        print(f"added {name} ({a.slug})" if name else f"{a.slug} is already on the watchlist")
        return 0
    if a.cmd == "discover":
        path, boards, leads = discover.run(a.city, config=load_config(a.config), out_dir=a.out,
                                           log=lambda m: print(m, file=sys.stderr))
        print(path)
        return 0

    config = load_config(a.config)
    sources = a.sources.split(",") if a.sources else None
    if sources and (bad := set(sources) - set(SOURCES)):
        ap.error(f"unknown source(s): {', '.join(sorted(bad))}")
    path, jobs = run(a.city, radius=a.radius, config=config, sources=sources, out_dir=a.out, quiet=a.quiet)
    mf = config.get("min_fit", 2)
    counts = {b: sum(bucket(j, mf) == b for j in jobs) for b in ("shortlist", "check", "german")}
    new = sum(j.is_new and bucket(j, mf) in counts for j in jobs)
    print(f"{path}\nshortlist {counts['shortlist']}, check {counts['check']}, "
          f"German required {counts['german']}, new {new}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
