"""Shared data types."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Job:
    source: str            # ba, personio, englishjobs, serper
    source_id: str         # unique within the source
    title: str
    company: str
    location: str = ""
    url: str = ""
    description: str = ""
    detail: str = "full"   # "full" = whole ad text, "snippet" = listing excerpt only
    distance_km: float | None = None
    distance_approx: bool = False
    posted: str = ""
    # Filled by classify.annotate()
    german: str = ""       # required / likely / optional / not_mentioned / unclear
    german_level: str = ""
    flags: list[str] = field(default_factory=list)
    fit: int = 0
    is_new: bool = False

    @property
    def key(self) -> str:
        """Identity across sources, so one ad found twice is listed once."""
        return f"{norm(self.company)}|{norm(self.title)}"


def norm(s: str) -> str:
    s = s.lower()
    s = re.sub(r"\((?:[mwfdxi]\s*/\s*){1,3}[mwfdxi]\)|\(all genders?\)|\(gn\*?\)|\(mensch\*?\)", " ", s)
    s = re.sub(r"\b(gmbh|ag|se|kg|co|mbh|inc|ltd|b\.v\.)\b", " ", s)
    return re.sub(r"[^a-z0-9äöüß]+", " ", s).strip()
