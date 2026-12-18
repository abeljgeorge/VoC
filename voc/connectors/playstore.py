"""Google Play reviews of a company's Android app(s).

Google offers no public review feed, so this uses the unofficial
`google-play-scraper` package (user decision D-097; the case study cites the
Amex India Play Store page). Collection is polite: newest-first batches of
200 with a fixed delay, stopping at the pack's DATE_FROM or a per-app cap.

Stored per review: id, rating, text, date, app version. Reviewer names and
avatars are NOT stored, and Amex's public replies are not used (they are the
company's words, not the customer's). Reviews accumulate across runs in
raw/playstore/<package>_<cc>.json.
"""
from __future__ import annotations

import json
import time

from .. import config
from .appstore import RELEVANT

MARKETS = {"us": "US", "gb": "UK", "in": "IN"}
APP_URL = "https://play.google.com/store/apps/details?id={pkg}&gl={cc}"


def _path(pkg: str, cc: str):
    return config.RAW_DIR / "playstore" / f"{pkg}_{cc}.json"


def collect(apps: dict[str, str], *, since: str = "2024-01-01", max_per_app: int = 6000,
            batch: int = 200, delay: float = 3.0) -> dict:
    """apps: {country_code: package}, e.g. {"in": "com.americanexpress.android.acctsvcs.in"}."""
    from google_play_scraper import Sort, reviews

    stats = {}
    for cc, pkg in apps.items():
        path = _path(pkg, cc)
        path.parent.mkdir(parents=True, exist_ok=True)
        stored = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        before, token, fetched, oldest = len(stored), None, 0, None
        while fetched < max_per_app:
            result, token = reviews(pkg, lang="en", country=cc, sort=Sort.NEWEST,
                                    count=batch, continuation_token=token)
            if not result:
                break
            for r in result:
                at = r["at"].date().isoformat() if r.get("at") else None
                oldest = at or oldest
                stored[r["reviewId"]] = {
                    "id": r["reviewId"], "rating": r.get("score"),
                    "content": r.get("content") or "", "date": at,
                    "version": r.get("reviewCreatedVersion"),
                }
            fetched += len(result)
            if (oldest and oldest < since) or token is None:
                break
            time.sleep(delay)
        path.write_text(json.dumps(stored, indent=1, ensure_ascii=False), encoding="utf-8")
        stats[cc] = {"stored": len(stored), "new": len(stored) - before, "oldest": oldest}
    return stats


class PlayStoreLoader:
    source = "play_review"

    def __init__(self, company: str, apps: dict[str, str]):
        self.company = company
        self.apps = apps

    def _reviews(self):
        for cc, pkg in sorted(self.apps.items()):
            path = _path(pkg, cc)
            if path.exists():
                for r in json.loads(path.read_text(encoding="utf-8")).values():
                    yield cc, pkg, r

    def fingerprint(self) -> list:
        return ["playstore", self.company] + sorted(
            f"{cc}{r['id']}{r['content']}" for cc, _, r in self._reviews())

    def load(self):
        for cc, pkg, r in self._reviews():
            text = (r.get("content") or "").strip()
            if not text or not RELEVANT.search(text):
                continue
            yield {
                "id": f"gp_{cc}_{r['id']}",
                "source": self.source,
                "source_id": r["id"],
                "created_at": r.get("date"),
                "text": text,
                "company": self.company,
                "market": MARKETS.get(cc, cc.upper()),
                "url": APP_URL.format(pkg=pkg, cc=cc),
                "metadata": json.dumps({"rating": r.get("rating"), "version": r.get("version")}),
            }
