"""Town geocoding via the BA job board's search (it echoes the coordinates of 'wo'), cached on disk."""

from __future__ import annotations

import json
import math
import re
import urllib.parse
from pathlib import Path

from .http import Http, HttpError

BA_SEARCH = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs"
BA_HEADERS = {"X-API-Key": "jobboerse-jobsuche"}


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def clean_place(place: str) -> str:
    """'Köln, Nordrhein-Westfalen, DE' -> 'Köln'; 'Cologne' -> 'Köln'."""
    p = re.split(r"[,;(/]| - ", place)[0].strip()
    return ALIASES.get(p.lower(), p)


ALIASES = {
    "cologne": "Köln", "koeln": "Köln", "dusseldorf": "Düsseldorf", "duesseldorf": "Düsseldorf",
    "munich": "München", "nuremberg": "Nürnberg", "monchengladbach": "Mönchengladbach",
    "wurselen": "Würselen", "julich": "Jülich", "duren": "Düren",
}


class Geocoder:
    def __init__(self, http: Http, cache_file: Path | None = None):
        self.http = http
        self.cache_file = cache_file
        self.cache: dict[str, list[float] | None] = {}
        if cache_file and cache_file.exists():
            self.cache = json.loads(cache_file.read_text(encoding="utf-8"))

    def coords(self, place: str) -> tuple[float, float] | None:
        name = clean_place(place)
        if not name or name.lower() in ("remote", "hybrid", "germany", "deutschland", "homeoffice"):
            return None
        if name not in self.cache:
            url = BA_SEARCH + "?" + urllib.parse.urlencode({"wo": name, "umkreis": 0, "size": 1, "was": "x"})
            try:
                data = self.http.get_json(url, BA_HEADERS)
                k = (data.get("woOutput") or {}).get("koordinaten") or []
                self.cache[name] = [k[0]["lat"], k[0]["lon"]] if k else None
            except (HttpError, ValueError, KeyError):
                return None  # don't cache failures
            self.save()
        c = self.cache[name]
        return (c[0], c[1]) if c else None

    def distance(self, origin: str, place: str) -> float | None:
        a, b = self.coords(origin), self.coords(place)
        return round(haversine_km(a, b)) if a and b else None

    def save(self) -> None:
        if self.cache_file:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            self.cache_file.write_text(json.dumps(self.cache, ensure_ascii=False, indent=0), encoding="utf-8")
