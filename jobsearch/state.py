"""What earlier runs saw, so each report can lead with what is new."""

from __future__ import annotations

import json
import re
from pathlib import Path


def _slug(city: str) -> str:
    return re.sub(r"[^a-z0-9äöüß]+", "-", city.lower()).strip("-")


class State:
    def __init__(self, state_dir: Path, city: str):
        self.path = state_dir / f"seen-{_slug(city)}.json"
        data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        self.seen: dict[str, str] = data.get("seen", {})
        self.last_run: str = data.get("last_run", "")

    def mark(self, keys: list[str], today: str) -> set[str]:
        """Record keys; return those not seen before."""
        new = {k for k in keys if k not in self.seen}
        for k in new:
            self.seen[k] = today
        return new

    def save(self, today: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"last_run": today, "seen": self.seen}, ensure_ascii=False, indent=0), encoding="utf-8")


class JsonCache(dict):
    def __init__(self, path: Path):
        super().__init__(json.loads(path.read_text(encoding="utf-8")) if path.exists() else {})
        self.path = path

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self, ensure_ascii=False), encoding="utf-8")
