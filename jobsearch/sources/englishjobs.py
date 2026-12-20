"""englishjobs.de listings (English-language ads). Only listing snippets, not full ad text."""

from __future__ import annotations

import urllib.parse

from bs4 import BeautifulSoup

from ..http import HttpError
from ..model import Job

BASE = "https://englishjobs.de"


def parse_listing(page_html: str) -> list[Job]:
    soup = BeautifulSoup(page_html, "html.parser")
    jobs = []
    for div in soup.select("div.js-job"):
        a, h3 = div.select_one("a.js-joblink"), div.select_one('[itemprop="title"]')
        if not a or not h3:
            continue
        lis = [li.get_text(" ", strip=True) for li in div.select("ul li")]
        snip = div.select_one("div.text-gray-400")
        jobs.append(Job(
            source="englishjobs", source_id=div.get("id", "") or h3.get_text(strip=True),
            title=h3.get_text(" ", strip=True),
            company=lis[0] if lis else "",
            location=lis[1] if len(lis) > 1 else "",
            posted=lis[2] if len(lis) > 2 else "",
            url=urllib.parse.urljoin(BASE, a.get("href", "")),
            description=snip.get_text(" ", strip=True) if snip else "",
            detail="snippet",
        ))
    return jobs


def pages(cfg: dict, city_cfg: dict) -> list[str]:
    paths = [f"/in/{c}" for c in city_cfg.get("englishjobs_cities", [])]
    region = city_cfg.get("englishjobs_region") or cfg.get("region")
    if region:
        paths += [f"/in/{region}/{cat}" for cat in cfg.get("categories", [])]
    return paths


def search(ctx) -> list[Job]:
    cfg = ctx.config.get("englishjobs", {})
    found: dict[str, Job] = {}
    for path in pages(cfg, ctx.city_cfg):
        for page in range(1, cfg.get("max_pages", 3) + 1):
            url = BASE + path + (f"?page={page}" if page > 1 else "")
            try:
                batch = parse_listing(ctx.http.get(url))
            except HttpError as e:
                ctx.log(f"englishjobs: {path}: {e}")
                break
            new = [j for j in batch if j.source_id not in found]
            for j in new:
                found[j.source_id] = j
            if not new:
                break
    jobs = []
    for j in found.values():
        j.distance_km = ctx.geo.distance(ctx.city, j.location)
        if j.distance_km is not None and j.distance_km <= ctx.radius:
            jobs.append(j)
    ctx.log(f"englishjobs: {len(found)} listings, {len(jobs)} within {ctx.radius} km")
    return jobs
