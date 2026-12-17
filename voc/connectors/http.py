"""Polite HTTP: one request at a time, a fixed delay between requests,
backoff on 429/5xx, and a generic User-Agent (no personal details)."""
from __future__ import annotations

import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "voc-public-research/0.1 (non-commercial analysis; rate-limited)"


class PoliteClient:
    def __init__(self, delay: float = 3.0, retries: int = 3, timeout: float = 60.0,
                 user_agent: str | None = USER_AGENT):
        """user_agent=None sends Python's standard 'Python-urllib/x.y' instead
        (still an honest script identifier) for sites whose firewall rejects
        unfamiliar agents, e.g. the CFPB API."""
        self.user_agent = user_agent
        self.delay = delay
        self.retries = retries
        self.timeout = timeout
        self._last = 0.0
        self.requests = 0

    def get(self, url: str, params: dict | list | None = None) -> bytes:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params, doseq=True)}"
        for attempt in range(self.retries + 1):
            wait = self.delay - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.requests += 1
            headers = {"User-Agent": self.user_agent} if self.user_agent else {}
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return resp.read()
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 500, 502, 503, 504) and attempt < self.retries:
                    time.sleep(self.delay * (2 ** (attempt + 1)))  # back off
                    continue
                raise
            except urllib.error.URLError:
                if attempt < self.retries:
                    time.sleep(self.delay * (2 ** (attempt + 1)))
                    continue
                raise
        raise RuntimeError("unreachable")
