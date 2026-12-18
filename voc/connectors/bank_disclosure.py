"""Indian bank complaint disclosures — STATISTICS only (no complaint text).

RBI requires every bank in India to publish an annual "Complaints Analysis":
complaints received / disposed / pending, complaints escalated to the RBI
Ombudsman (OBOs) and how those ended, and the top grounds of complaint. Amex
India (American Express Banking Corp.) also publishes its top 5 complaint
categories, where "Card Member Disputes" is #1 in every year we have.

Rows go to `public_complaint_stats` and are counted / shown in code; they are
never sent to a model. Periods are Indian financial years (April-March), keyed
by the year they END in for the date window (FY2023-24 -> 2024-03-31).

The parser is strict: any figure it can't find raises, so a layout change
fails loudly instead of silently dropping numbers.
"""
from __future__ import annotations

import re

from .. import config
from .http import PoliteClient

# Category labels used in the "Top 5 Complaint Category" chart. The chart's
# labels come out of the PDF wrapped and run together, so they are matched
# against this list and paired with the numbers by position.
TOP5_LABELS = [
    "Card Member Disputes",
    "Billing, Payments, Fraud and Disputes",
    "Rates, Interest & Fees",
    "Product Benefits or Enrollment Services",
    "Account Maintenance",
    "Account Application, Issuance or Purchase",
]

_SUMMARY = {
    "pending_start": r"No of complaints pending at the beginning\s+of the year\s+([\d,]+)",
    "received": r"No of complaints received during the Year\s+([\d,]+)",
    "disposed": r"No of complaints disposed during the year\s+([\d,]+)",
    "pending_end": r"No of complaints outstanding at the end of the year\s+([\d,]+)",
    "ombudsman_maintainable": r"maintainable complaints received by the bank from OBOs\s+([\d,]+)",
    "ombudsman_for_bank": r"resolved in favor of the\s+([\d,]+)",
    "ombudsman_conciliated": r"advisories issued by BOs\s+([\d,]+)",
}
_GROUND_ROW = re.compile(
    r"^(?P<ground>[A-Za-z][^\d\n]*?)\s+(?P<start>\d+)\s+(?P<received>\d+)\s+"
    r"(?P<change>-?[\d.]+%)\s+(?P<end>\d+)\s+(?P<over30>\d+)\s*$", re.M)


def _dir(company_slug: str):
    return config.RAW_DIR / "bank_disclosure" / company_slug


def collect(company_slug: str, reports: dict[str, str], *, delay: float = 2.0) -> dict:
    """reports: {"FY2024-25": url, ...}. Downloads each PDF once (cached)."""
    client = PoliteClient(delay=delay)
    out = _dir(company_slug)
    out.mkdir(parents=True, exist_ok=True)
    stats = {}
    for period, url in sorted(reports.items()):
        path = out / f"{period}.pdf"
        if not path.exists():
            path.write_bytes(client.get(url))
        stats[period] = path.stat().st_size
    return stats


def _num(s: str) -> int:
    return int(s.replace(",", ""))


def parse(text: str) -> dict:
    """Current-year figures from one disclosure's text."""
    flat = re.sub(r"\s+", " ", text)
    summary = {}
    for key, pat in _SUMMARY.items():
        m = re.search(pat, flat)
        if not m:
            raise ValueError(f"disclosure: '{key}' not found")
        summary[key] = _num(m.group(1))

    # Top-5 categories: five numbers after the heading, then the labels.
    m = re.search(r"Top 5 Complaint Category\s+((?:[\d,]+\s+){5})(.*?)Complaint Analysis", text, re.S)
    if not m:
        raise ValueError("disclosure: top-5 category block not found")
    values = [_num(v) for v in m.group(1).split()]
    label_text = re.sub(r"\s+", " ", m.group(2))
    found = sorted((label_text.find(lbl), lbl) for lbl in TOP5_LABELS if lbl in label_text)
    if len(found) != 5:
        raise ValueError(f"disclosure: expected 5 top-category labels, got {[l for _, l in found]}")
    top5 = {lbl: v for (_, lbl), v in zip(found, values)}

    # Grounds table: only the "Current Year" block.
    cur = re.search(r"Current Year \(\d{4}-\d{4}\)(.*?)(?:Previous Year|\Z)", text, re.S)
    if not cur:
        raise ValueError("disclosure: grounds table not found")
    grounds = {}
    for g in _GROUND_ROW.finditer(cur.group(1)):
        name = re.sub(r"\s+", " ", g["ground"]).strip()
        if name != "Total":
            grounds[name] = _num(g["received"])
    if not grounds or sum(grounds.values()) != summary["received"]:
        raise ValueError(f"disclosure: grounds {sum(grounds.values())} != received "
                         f"{summary['received']}")
    return {"summary": summary, "top_categories": top5, "grounds": grounds}


class BankDisclosureLoader:
    source = "bank_disclosure"

    def __init__(self, company_slug: str, label: str, market: str, reports: dict[str, str]):
        self.slug, self.label, self.market, self.reports = company_slug, label, market, reports

    def _files(self):
        d = _dir(self.slug)
        return sorted(d.glob("FY*.pdf")) if d.exists() else []

    def fingerprint(self) -> list:
        return ["bank_disclosure", self.slug] + [p.read_bytes() for p in self._files()]

    def load(self):
        from pypdf import PdfReader

        for path in self._files():
            period = path.stem                                   # FY2024-25
            end_year = 2000 + int(period[-2:])                   # FY2024-25 -> 2025
            text = "\n".join(p.extract_text() for p in PdfReader(path).pages)
            parsed = parse(text)
            for dimension, values in (("summary", parsed["summary"]),
                                      ("top_category", parsed["top_categories"]),
                                      ("ground", parsed["grounds"])):
                for category, value in values.items():
                    yield {
                        "source": self.source, "company": self.label, "market": self.market,
                        "period": period, "period_end": f"{end_year}-03-31",
                        "dimension": dimension, "category": category, "value": value,
                        "url": self.reports.get(period),
                    }
