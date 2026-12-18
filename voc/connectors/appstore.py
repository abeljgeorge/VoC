"""Apple App Store customer reviews via Apple's public RSS feed.

The feed only exposes the ~500 most recent reviews per app and country, so
`collect` MERGES into the stored file: running it periodically accumulates a
longer history. The loader keeps only reviews that mention disputes / fraud.
"""
from __future__ import annotations

import json
import re

from .. import config
from .http import PoliteClient

FEED = "https://itunes.apple.com/{cc}/rss/customerreviews/page={page}/id={app}/sortby=mostrecent/json"
APP_URL = "https://apps.apple.com/{cc}/app/id{app}"
MARKETS = {"us": "US", "gb": "UK", "in": "IN"}

# No bare "merchant"/"claim": on a card app those mostly mean merchant offers
# and claiming rewards, not disputes.
RELEVANT = re.compile(
    r"disput|charge ?back|fraud|unauthori[sz]ed|scam|refund|didn.t (?:make|recogni[sz]e|authori[sz]e)|"
    r"don.t recogni[sz]e",
    re.I,
)


def _path(app: int, cc: str):
    return config.RAW_DIR / "appstore" / f"{app}_{cc}.json"


def collect(apps: dict[str, int], *, delay: float = 2.0, pages: int = 10) -> dict:
    """apps: {country_code: app_id}, e.g. {"us": 362348516, "gb": 399021772}."""
    client = PoliteClient(delay=delay)
    stats = {}
    for cc, app in apps.items():
        path = _path(app, cc)
        path.parent.mkdir(parents=True, exist_ok=True)
        stored = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        before = len(stored)
        empty_run = 0
        for page in range(1, pages + 1):
            data = json.loads(client.get(FEED.format(cc=cc, page=page, app=app)))
            entries = [e for e in data.get("feed", {}).get("entry", []) if "im:rating" in e]
            if not entries:
                # Apple's feed sometimes returns an empty page mid-sequence
                # (seen on page 1 for India while page 2 had 50 reviews), so
                # only two empty pages in a row mean the end.
                empty_run += 1
                if empty_run >= 2:
                    break
                continue
            empty_run = 0
            for e in entries:
                rid = e["id"]["label"]
                stored[rid] = {
                    "id": rid,
                    "rating": int(e["im:rating"]["label"]),
                    "title": e["title"]["label"],
                    "content": e["content"]["label"],
                    "updated": e["updated"]["label"],
                    "version": e.get("im:version", {}).get("label"),
                }
        path.write_text(json.dumps(stored, indent=1, ensure_ascii=False), encoding="utf-8")
        stats[cc] = {"stored": len(stored), "new": len(stored) - before}
    return stats


class AppStoreLoader:
    source = "app_review"

    def __init__(self, company: str, apps: dict[str, int]):
        self.company = company
        self.apps = apps

    def _reviews(self):
        for cc, app in sorted(self.apps.items()):
            path = _path(app, cc)
            if path.exists():
                for r in json.loads(path.read_text(encoding="utf-8")).values():
                    yield cc, app, r

    def fingerprint(self) -> list:
        return ["appstore", self.company] + sorted(
            f"{cc}{r['id']}{r['content']}" for cc, _, r in self._reviews())

    def load(self):
        for cc, app, r in self._reviews():
            text = f"{r['title']}. {r['content']}".strip()
            if not RELEVANT.search(text):
                continue
            yield {
                "id": f"as_{cc}_{r['id']}",
                "source": self.source,
                "source_id": r["id"],
                "created_at": (r.get("updated") or "")[:10] or None,
                "text": text,
                "company": self.company,
                "market": MARKETS.get(cc, cc.upper()),
                "url": APP_URL.format(cc=cc, app=app),
                "metadata": json.dumps({"rating": r["rating"], "version": r.get("version")}),
            }
