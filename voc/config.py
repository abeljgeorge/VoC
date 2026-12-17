"""Central paths and constants. Keep secrets out of here — read them from env."""
from __future__ import annotations

import os
from pathlib import Path

# Repo root = parent of the `voc` package directory.
ROOT = Path(__file__).resolve().parent.parent

# Active domain pack (voc/domains/<name>.py). Set by `--domain` or VOC_DOMAIN.
DEFAULT_DOMAIN = "wellness_app"


def domain_name() -> str:
    return os.environ.get("VOC_DOMAIN", DEFAULT_DOMAIN)


def db_path() -> Path:
    """One SQLite file per domain so packs never mix rows (git-ignored).
    The original wellness pipeline keeps its historical name, voc.db."""
    if "VOC_DB" in os.environ:
        return Path(os.environ["VOC_DB"])
    name = domain_name()
    return ROOT / ("voc.db" if name == DEFAULT_DOMAIN else f"voc_{name}.db")


# Back-compat for callers that read the constant (wellness default).
DB_PATH = db_path()

# Synthetic data pack (wellness_app domain).
DATA_DIR = ROOT / "voc_synthetic_data"
TICKETS_CSV = DATA_DIR / "02_tickets" / "tickets.csv"

# Raw public data written by `python -m voc.collect` (git-ignored).
RAW_DIR = ROOT / "raw"

# Export target for the read-only dashboard (git-ignored).
EXPORT_DIR = ROOT / "exports"

# In-process model identifiers (managed by voc/models.py, one at a time — I6).
EMBED_MODEL = os.environ.get("VOC_EMBED_MODEL", "intfloat/multilingual-e5-small")
WHISPER_SIZE = os.environ.get("VOC_WHISPER_SIZE", "base")
WHISPER_COMPUTE = os.environ.get("VOC_WHISPER_COMPUTE", "int8")
