"""Google search via Serper for ads on hosted job boards small firms use (Personio, Join, Greenhouse...)."""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

from .personio import strip_html
from ..http import HttpError
from ..model import Job

API = "https://google.serper.dev/search"
JOB_HOSTS = re.compile(r"(jobs\.personio\.(de|com)|join\.com|greenhouse\.io|jobs\.lever\.co|jobs\.ashbyhq\.com|"
                       r"recruitee\.com|smartrecruiters\.com|apply\.workable\.com|softgarden\.io|jobs\.b-ite\.com)")
_HREF = re.compile(r'HREF="([^"]+)"', re.I)


def resolve(ctx, link: str) -> str:
    """Serper sometimes returns google.com/goto redirect links; find the real target."""
    if "google.com/goto" not in link:
        return link
    try:
        out = ctx.http.redirect_target(link)
    except HttpError:
        return link
    if out.startswith("http"):
        return out
    m = _HREF.search(out)
    return m.group(1).replace("&amp;", "&") if m else link


def company_from(title: str, url: str) -> str:
    m = re.search(r"(?:Jobs at|Jobs bei|Karriere bei|Careers at|bei)\s+(.+?)\s*(?:[-|–]|$)", title)
    if m:
        return m.group(1).strip()
    host = urlparse(url).hostname or ""
    sub = host.split(".")[0]
    return sub.replace("-gmbh", "").replace("-", " ").title() if sub not in ("join", "www", "job-boards", "jobs") else ""


def clean_title(title: str) -> str:
    return re.split(r"\s+[|–]\s+|\s+-\s+Jobs?\b|\s+at\s+\S", title)[0].strip()


def page_text(ctx, url: str) -> str:
    cached = ctx.detail_cache.get(f"web:{url}")
    if cached is not None:
        return cached
    try:
        raw = ctx.http.get(url)
    except HttpError:
        return ""
    raw = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
    text = strip_html(raw)[:20000]
    ctx.detail_cache[f"web:{url}"] = text
    return text


def search(ctx) -> list[Job]:
    cfg = ctx.config.get("serper", {})
    key = os.environ.get("SERPER_API_KEY")
    if not key:
        ctx.log("serper: SERPER_API_KEY not set, skipped")
        return []
    places = ctx.city_cfg.get("serper_places") or [ctx.city]
    seen: dict[str, Job] = {}
    for place in places:
        for tpl in cfg.get("templates", []):
            q = tpl.format(place=place)
            try:
                data = ctx.http.post_json(API, {"q": q, "gl": "de", "num": cfg.get("num", 10)}, {"X-API-KEY": key})
            except (HttpError, ValueError) as e:
                ctx.log(f"serper: {e}")
                continue
            for r in data.get("organic", []):
                url = resolve(ctx, r.get("link", ""))
                if not JOB_HOSTS.search(url) or url in seen or not re.search(r"/(job|jobs|o|p)/", url):
                    continue
                seen[url] = Job(
                    source="serper", source_id=url, title=clean_title(r.get("title", "")),
                    company=company_from(r.get("title", ""), url), location=place, url=url,
                    description=r.get("snippet", ""), detail="snippet",
                    distance_km=ctx.geo.distance(ctx.city, place), distance_approx=True)
    for j in seen.values():
        text = page_text(ctx, j.url)
        if text:
            j.description, j.detail = text, "full"
            m = re.search(r"\|\s*(?:Jobs at|Jobs bei|Karriere bei)\s+([^\n|]+)", text[:600])
            if m and (not j.company or j.company.startswith(".")):
                j.company = m.group(1).strip()
    ctx.log(f"serper: {len(seen)} ads on job-board hosts")
    return list(seen.values())
