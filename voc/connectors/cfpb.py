"""US CFPB Consumer Complaint Database — STRUCTURED fields only.

As of Dec 2026 the public database no longer publishes consumer narratives
(the column is absent from both the API and the bulk CSV, and the
`has_narrative` filter has no effect). What remains is still useful: issue,
sub-issue, date, state, the company's response (e.g. "Closed with monetary
relief") and timeliness. These rows go to `public_complaints` and are counted
in code for volume / trend / outcome — they are never sent to a model.
"""
from __future__ import annotations

import csv
import io

from .. import config
from .http import PoliteClient

API = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/"
DETAIL = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/detail/{id}"

# Current and legacy product names, and the dispute / fraud related issues.
PRODUCTS = ["Credit card", "Credit card or prepaid card"]
DISPUTE_ISSUES = [
    "Problem with a purchase shown on your statement",
    "Billing disputes",
    "Identity theft / Fraud / Embezzlement",
    "Problem with fraud alerts or security freezes",
    "Unauthorized transactions or other transaction problem",
]


def _path(company: str):
    slug = company.lower().replace(" ", "_")
    return config.RAW_DIR / "cfpb" / f"{slug}.csv"


def collect(company: str, *, size: int = 10000, delay: float = 2.0) -> dict:
    """company: the CFPB company name, e.g. 'AMERICAN EXPRESS COMPANY'."""
    client = PoliteClient(delay=delay, user_agent=None)  # CFPB rejects custom agents
    params = [("company", company), ("format", "csv"), ("size", size),
              ("sort", "created_date_desc"), ("no_aggs", "true")]
    params += [("product", p) for p in PRODUCTS]
    params += [("issue", i) for i in DISPUTE_ISSUES]
    body = client.get(API, params)
    path = _path(company)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    n = sum(1 for _ in csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))
    return {"complaints": n}


class CfpbLoader:
    source = "cfpb_complaint"

    def __init__(self, company: str, label: str):
        self.company = company   # CFPB's name for the company
        self.label = label       # our display name, e.g. "American Express"

    def fingerprint(self) -> list:
        p = _path(self.company)
        return ["cfpb", self.company, p.read_bytes() if p.exists() else b""]

    def load(self):
        p = _path(self.company)
        if not p.exists():
            return
        with p.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                cid = r["Complaint ID"]
                yield {
                    "id": f"cfpb_{cid}",
                    "source": self.source,
                    "company": self.label,
                    "market": "US",
                    "date_received": (r.get("Date received") or "")[:10],
                    "product": r.get("Product"),
                    "sub_product": r.get("Sub-product"),
                    "issue": r.get("Issue"),
                    "sub_issue": r.get("Sub-issue"),
                    "company_response": r.get("Company response to consumer"),
                    "timely": r.get("Timely response?"),
                    "state": r.get("State"),
                    "url": DETAIL.format(id=cid),
                }
