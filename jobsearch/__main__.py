"""CLI: python3 -m jobsearch run --city Baesweiler [--radius 100] [--sources ba,personio]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pipeline import SOURCES, load_config, run
from .report import bucket


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jobsearch", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="search all sources for one city and write the report")
    r.add_argument("--city", required=True)
    r.add_argument("--radius", type=int, help="km, straight line (default: from config)")
    r.add_argument("--sources", help=f"comma-separated subset of: {', '.join(SOURCES)}")
    r.add_argument("--config", type=Path, help="config file (default: jobsearch/config.json)")
    r.add_argument("--out", type=Path, help="output folder (default: output_dir in config)")
    r.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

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
