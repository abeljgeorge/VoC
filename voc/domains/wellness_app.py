"""Domain pack: fictional wellness/fitness app (the synthetic data pack).

This is the original pipeline expressed as a pack. It pins the original static
extraction model and prompts, so its cache keys — and the banked stage 2/3
baselines — are unchanged by the move to packs.
"""
from __future__ import annotations

import csv
import json

from .. import config
from ..schemas import ExtractionResult

NAME = "wellness_app"
COMPANY = None
EXTRACTION_MODEL = ExtractionResult

FEATURE_AREAS = {
    "billing": "charges, renewals, refunds, cancellation",
    "food_tracking": "food logging, calories, barcode, portions",
    "device_sync": "wearables and step / sleep sync",
    "onboarding": "signup and first-run setup",
    "login_stability": "login, OTP, crashes, speed",
    "coaching": "human coach responsiveness and value",
    "personalization": "diet plans fitting the user's needs",
    "other": "anything else",
}
JOURNEY_STAGES: dict[str, str] = {}
SOURCE_WEIGHTS = {"support_ticket": 0.6}
CHURN_FLAGS = ["cancel", "refund", "competitor", "uninstall"]


class TicketsLoader:
    source = "support_ticket"

    def fingerprint(self) -> list:
        # Same parts the pre-pack stage 0 hashed, so its cache key is stable.
        parts: list = ["tickets"]
        if config.TICKETS_CSV.exists():
            parts.append(config.TICKETS_CSV.read_bytes())
        return parts

    def load(self):
        path = config.TICKETS_CSV
        if not path.exists():
            raise FileNotFoundError(f"tickets file not found: {path}")
        with path.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                yield {
                    "id": r["id"],
                    "source": r["source"],
                    "source_id": _ticket_id(r.get("metadata")),
                    "created_at": r["date"],
                    "text": r["text"],
                    "metadata": r.get("metadata"),
                }


def _ticket_id(metadata: str | None) -> str | None:
    if not metadata:
        return None
    try:
        return json.loads(metadata).get("ticket_id")
    except (json.JSONDecodeError, AttributeError):
        return None


def text_sources() -> list:
    return [TicketsLoader()]


def structured_sources() -> list:
    return []
