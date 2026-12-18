"""UK Financial Ombudsman Service (FOS) published final decisions.

Collection uses the public keyword search only. Filtering by business is behind
a reCAPTCHA on the FOS site, and we do not try to get around it: we run plain
keyword searches (which the site serves without a captcha, and robots.txt
allows), keep results whose listed business is the company under study, and
download each decision PDF once into raw/fos/<company>/.

Decisions are anonymised by FOS ("Mrs H"). The loader keeps only the complaint
and "What happened" sections (the customer's story, before the ombudsman's
reasoning), and only decisions that are about disputes / fraud / chargebacks.
"""
from __future__ import annotations

import io
import json
import re
from datetime import datetime
from pathlib import Path

from .. import config
from .http import PoliteClient

BASE = "https://www.financial-ombudsman.org.uk"
SEARCH = BASE + "/businesses/resolving-complaint/ombudsman-decisions/search"
PDF_URL = BASE + "/decision/{drn}.pdf"

DEFAULT_QUERIES = ["chargeback", "section 75", "dispute", "fraud"]

# Decision is in scope if the customer's story mentions one of these.
RELEVANT = re.compile(
    r"charge ?back|section 75|\bs75\b|disput|unauthori[sz]ed|fraud|scam|"
    r"didn.t (?:recogni[sz]e|authori[sz]e|make)|not recogni[sz]e|refund|"
    r"temporary credit|merchant|"
    # Added 18 Dec (D-096): dispute cases the first filter missed.
    r"without (?:his|her|their|my) (?:approval|consent|permission|authori[sz]ation)|"
    r"(?:bought|purchased|paid for) (?:\w+ ){0,6}(?:using|with|on) (?:his|her|their|my) "
    r"(?:\w+ )?(?:credit )?card|repair or replacement|"
    r"block(?:ed|ing)? (?:his|her|their|my) (?:card|account|transactions?)|"
    r"transactions? (?:were |was |being )?blocked",
    re.I,
)
_MAX_CHARS = 6000


def _slug(company: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", company.lower()).strip("_")


def raw_dir(company: str) -> Path:
    return config.RAW_DIR / "fos" / _slug(company)


# --- collect (network) ------------------------------------------------------
_ITEM = re.compile(r'<li>\s*<a href="decision/(DRN-\d+)\.pdf"(.*?)</li>', re.S)
_MAIN = re.compile(r'class="search-result__info-main">(.*?)</div>', re.S)
_TAG = re.compile(r'class="search-result__tag[^"]*">([^<]*)<', re.S)


def _parse_results(html: str) -> list[dict]:
    out = []
    for drn, body in _ITEM.findall(html):
        main = _MAIN.search(body)
        parts = []
        if main:
            for seg in main.group(1).split('<span class="search-result__separator"></span>'):
                txt = re.sub(r"<[^>]+>", " ", seg)
                txt = re.sub(r"\s+", " ", txt).strip()
                if txt:
                    parts.append(txt)
        date = parts[0] if parts else ""
        outcome = parts[-1] if len(parts) >= 2 else ""
        business = " ".join(parts[1:-1]) if len(parts) >= 3 else ""
        tag = _TAG.search(body)
        out.append({"drn": drn, "date": date, "business": business,
                    "outcome": outcome, "sector": tag.group(1).strip() if tag else ""})
    return out


def collect(company: str, *, queries: list[str] | None = None, max_decisions: int = 300,
            max_pages_per_query: int = 40, delay: float = 3.0) -> dict:
    queries = queries or DEFAULT_QUERIES
    root = raw_dir(company)
    (root / "txt").mkdir(parents=True, exist_ok=True)
    index_path = root / "index.json"
    index: dict[str, dict] = (json.loads(index_path.read_text(encoding="utf-8"))
                              if index_path.exists() else {})
    client = PoliteClient(delay=delay)
    per_query = max(1, max_decisions // len(queries))

    for q in queries:
        found = 0
        for page in range(max_pages_per_query):
            html = client.get(SEARCH, {"Keyword": f"{company} {q}", "Sort": "date",
                                       "Start": page * 10}).decode("utf-8", "replace")
            results = _parse_results(html)
            if not results:
                break
            for r in results:
                if company.lower() not in r["business"].lower():
                    continue  # mentions the company, but the complaint is about someone else
                entry = index.setdefault(r["drn"], {**r, "queries": []})
                if q not in entry["queries"]:
                    entry["queries"].append(q)
                found += 1
            index_path.write_text(json.dumps(index, indent=1), encoding="utf-8")
            if found >= per_query:
                break
        print(f"    [fos] '{company} {q}': {found} decisions about {company}")

    n_new = 0
    for drn in sorted(index):
        txt_path = root / "txt" / f"{drn}.txt"
        if txt_path.exists():
            continue
        try:
            pdf = client.get(PDF_URL.format(drn=drn))
            txt_path.write_text(_pdf_text(pdf), encoding="utf-8")
            n_new += 1
        except Exception as exc:  # one bad PDF must not stop the batch
            print(f"    [fos] {drn} skipped: {type(exc).__name__}: {exc}")
    return {"decisions_indexed": len(index), "pdfs_downloaded": n_new,
            "requests": client.requests}


def _pdf_text(pdf: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    text = re.sub(r"(?m)^\s*DRN-\d+\s*$", "", text)   # running page headers
    return text


# --- load (offline) ---------------------------------------------------------
# Where the customer's side ends and the ombudsman's reasoning begins. Headings
# vary between decisions, so match the headings and the fixed sentences that
# open the findings or quote a provisional decision.
_SECTION_END = re.compile(
    r"(?m)^\s*(?:What I.ve (?:provisionally )?decided|My (?:provisional|final) decision|(?:My|Provisional) findings)"
    r"|I issued (?:a|my) provisional decision"
    r"|I.ve considered all the available evidence and arguments"
)


def _is_intro(text: str, m: re.Match) -> bool:
    return (m.group(0).startswith("I issued")
            and re.search(r"(?i)\b(?:below|copy|extract)\b", text[m.end(): m.end() + 250]) is not None)


def story(text: str) -> str:
    """'The complaint' + 'What happened': the customer's side, pre-reasoning."""
    start = text.find("The complaint")
    if start < 0:
        start = text.find("Complaint")   # some decisions drop the "The"
    text = text[start:] if start >= 0 else text
    # "I issued a provisional decision ... below is a copy" introduces the
    # story rather than ending it, so that marker is skipped.
    end = next((m for m in _SECTION_END.finditer(text) if not _is_intro(text, m)), None)
    body = text[: end.start()] if end else text
    # Re-flow PDF line breaks into paragraphs so quotes are matchable.
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"(?<!\n)\n(?!\n)", " ", body)
    body = re.sub(r"[ \t]{2,}", " ", body)
    body = re.sub(r"\n{2,}", "\n\n", body).strip()
    return body[:_MAX_CHARS]


def _iso(date: str) -> str | None:
    try:
        return datetime.strptime(date, "%d %b %Y").date().isoformat()
    except ValueError:
        return None


class FosLoader:
    source = "ombudsman_decision"

    def __init__(self, company: str):
        self.company = company
        self.root = raw_dir(company)

    def _entries(self):
        index_path = self.root / "index.json"
        if not index_path.exists():
            return []
        index = json.loads(index_path.read_text(encoding="utf-8"))
        out = []
        for drn in sorted(index):
            p = self.root / "txt" / f"{drn}.txt"
            if p.exists():
                out.append((index[drn], p.read_text(encoding="utf-8")))
        return out

    def fingerprint(self) -> list:
        return ["fos", self.company] + [e["drn"] + t for e, t in self._entries()]

    def load(self):
        for entry, text in self._entries():
            body = story(text)
            if not RELEVANT.search(body):
                continue
            yield {
                "id": f"fos_{entry['drn']}",
                "source": self.source,
                "source_id": entry["drn"],
                "created_at": _iso(entry["date"]),
                "text": body,
                "company": self.company,
                "market": "UK",
                "url": PDF_URL.format(drn=entry["drn"]),
                "metadata": json.dumps({"business": entry["business"],
                                        "outcome": entry["outcome"],
                                        "sector": entry["sector"],
                                        "queries": entry["queries"]}),
            }
