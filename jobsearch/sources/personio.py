"""Watchlist companies on Personio: every company has a public XML job feed."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

from ..http import HttpError
from ..model import Job


def strip_html(s: str) -> str:
    s = re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", s or "")
    s = re.sub(r"<li[^>]*>", "\n- ", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def parse_feed(xml_text: str, slug: str, company: str = "") -> list[Job]:
    root = ET.fromstring(xml_text.strip())
    jobs = []
    for p in root.findall("position"):
        pid = p.findtext("id", "")
        offices = [p.findtext("office", "")] + [o.text or "" for o in p.findall("additionalOffices/office")]
        offices = [x.strip() for o in offices for x in o.split(",") if x.strip()]
        desc = "\n".join(
            f"{d.findtext('name', '')}\n{strip_html(d.findtext('value', ''))}" for d in p.findall("jobDescriptions/jobDescription"))
        jobs.append(Job(
            source="personio", source_id=f"{slug}:{pid}",
            title=(p.findtext("name") or "").strip(),
            company=company or (p.findtext("subcompany") or slug).strip(),
            location=", ".join(dict.fromkeys(offices)),
            url=f"https://{slug}.jobs.personio.de/job/{pid}?language=en",
            description=desc, posted=(p.findtext("createdAt") or "")[:10],
        ))
    return jobs


def search(ctx) -> list[Job]:
    jobs = []
    for entry in ctx.config.get("watchlist", []):
        slug = entry.get("personio")
        if not slug:
            continue
        try:
            text = ctx.http.get(f"https://{slug}.jobs.personio.de/xml?language=en")
            feed = parse_feed(text, slug, entry.get("name", ""))
        except (HttpError, ET.ParseError) as e:
            ctx.log(f"personio: {slug}: {e}")
            continue
        for j in feed:
            dists = [d for d in (ctx.geo.distance(ctx.city, o) for o in j.location.split(", ")) if d is not None]
            j.distance_km = min(dists) if dists else None
            if j.distance_km is None or j.distance_km <= ctx.radius:
                jobs.append(j)
    ctx.log(f"personio: {len(jobs)} postings from {len(ctx.config.get('watchlist', []))} watchlist companies")
    return jobs
