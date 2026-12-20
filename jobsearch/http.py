"""Minimal HTTP client on the standard library, swappable for a fake in tests."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

USER_AGENT = "Mozilla/5.0 (compatible; jobsearch/1.0)"


class HttpError(Exception):
    pass


class Http:
    def __init__(self, timeout: float = 30, retries: int = 2, pause: float = 0.3):
        self.timeout = timeout
        self.retries = retries
        self.pause = pause

    def request(self, url: str, headers: dict | None = None, data: bytes | None = None,
                follow_redirects: bool = True) -> str:
        hdrs = {"User-Agent": USER_AGENT}
        hdrs.update(headers or {})
        last: Exception | None = None
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(url, headers=hdrs, data=data)
            try:
                opener = urllib.request.build_opener() if follow_redirects else \
                    urllib.request.build_opener(_NoRedirect())
                with opener.open(req, timeout=self.timeout) as resp:
                    body = resp.read().decode(resp.headers.get_content_charset() or "utf-8", "replace")
                time.sleep(self.pause)
                return body
            except urllib.error.HTTPError as e:
                if not follow_redirects and e.code in (301, 302, 303, 307, 308):
                    return e.headers.get("Location", "")
                last = e
                if e.code in (400, 401, 403, 404):
                    break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = e
            time.sleep(1.5 * (attempt + 1))
        raise HttpError(f"{url}: {last}")

    def get(self, url: str, headers: dict | None = None) -> str:
        return self.request(url, headers)

    def get_json(self, url: str, headers: dict | None = None):
        return json.loads(self.get(url, headers))

    def post_json(self, url: str, payload: dict, headers: dict | None = None):
        hdrs = {"Content-Type": "application/json"}
        hdrs.update(headers or {})
        return json.loads(self.request(url, hdrs, json.dumps(payload).encode()))

    def redirect_target(self, url: str) -> str:
        """Location of a redirect without following it ('' if none)."""
        return self.request(url, follow_redirects=False)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
