"""Bundesagentur für Arbeit job board (public REST API used by arbeitsagentur.de)."""

from __future__ import annotations

import base64
import html
import urllib.parse

from ..classify import AGENCY_NAMES, SENIOR, STUDENT
from ..http import HttpError
from ..model import Job

SEARCH = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs"
DETAIL = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v4/jobdetails/"
HEADERS = {"X-API-Key": "jobboerse-jobsuche"}
PUBLIC_URL = "https://www.arbeitsagentur.de/jobsuche/jobdetail/"


def parse_search(data: dict) -> list[Job]:
    jobs = []
    for r in data.get("ergebnisliste") or []:
        ref = r.get("referenznummer")
        if not ref:
            continue
        loc = (r.get("stellenlokationen") or [{}])[0].get("adresse", {})
        jobs.append(Job(
            source="ba", source_id=ref,
            title=html.unescape(r.get("stellenangebotsTitel", "")).strip(),
            company=html.unescape(r.get("firma") or "").strip(),
            location=loc.get("ort", ""),
            url=r.get("externeURL") or PUBLIC_URL + ref,
            distance_km=r.get("entfernung"),
            posted=r.get("datumErsteVeroeffentlichung", ""),
            detail="snippet",
        ))
    return jobs


def worth_detail(job: Job, profile: dict) -> bool:
    """Only fetch full text for titles that could fit; keeps runs fast."""
    t = job.title.lower()
    if STUDENT.search(t) or SENIOR.search(t) or AGENCY_NAMES.search(job.company):
        return False
    if any(n in t for n in profile.get("negative", [])):
        return False
    return any(k in t for k in profile.get("positive", {}))


def fetch_detail(ctx, job: Job) -> None:
    cached = ctx.detail_cache.get(f"ba:{job.source_id}")
    if cached is None:
        ref64 = base64.b64encode(job.source_id.encode()).decode()
        try:
            d = ctx.http.get_json(DETAIL + ref64, HEADERS)
        except (HttpError, ValueError):
            return
        cached = d.get("stellenangebotsBeschreibung") or ""
        ctx.detail_cache[f"ba:{job.source_id}"] = cached
    job.description = cached
    job.detail = "full" if cached else "snippet"


def search(ctx) -> list[Job]:
    cfg = ctx.config.get("ba", {})
    found: dict[str, Job] = {}
    for q in cfg.get("queries", []):
        for page in range(1, cfg.get("max_pages", 2) + 1):
            url = SEARCH + "?" + urllib.parse.urlencode({
                "was": q, "wo": ctx.city, "umkreis": ctx.radius, "size": 100, "page": page, "angebotsart": 1})
            try:
                data = ctx.http.get_json(url, HEADERS)
            except (HttpError, ValueError) as e:
                ctx.log(f"ba: {q} p{page}: {e}")
                break
            batch = parse_search(data)
            for j in batch:
                found.setdefault(j.source_id, j)
            if len(batch) < 100:
                break
    jobs = list(found.values())
    todo = [j for j in jobs if worth_detail(j, ctx.config.get("profile", {}))]
    for j in todo[: cfg.get("detail_limit", 300)]:
        fetch_detail(ctx, j)
    ctx.log(f"ba: {len(jobs)} postings, {len(todo)} worth a closer look")
    return todo
