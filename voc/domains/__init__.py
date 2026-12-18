"""Domain packs — everything that changes between subject areas, as config.

A pack is a module in this package exposing:

    NAME: str                          # also the prompts/<NAME>/ folder
    COMPANY: str | None                # company under study (None = n/a)
    FEATURE_AREAS: dict[str, str]      # taxonomy key -> description
    JOURNEY_STAGES: dict[str, str]     # key -> description; {} = not tagged
    SOURCE_WEIGHTS: dict[str, float]   # source -> evidence confidence (0..1)
    CHURN_FLAGS: list[str]             # attrition signals (stage 5)
    DATE_FROM / DATE_TO: str           # optional ISO window applied in stage 0
    def text_sources() -> list         # loaders yielding `items` rows
    def structured_sources() -> list   # loaders yielding `public_complaints` rows

The extraction contract (stage 2) is built from FEATURE_AREAS and
JOURNEY_STAGES, so a new domain needs no schema code. Each pack's prompts live
in voc/prompts/<NAME>/; `prompt()` refuses a prompt that doesn't mention every
taxonomy key, which keeps the prompt hash (part of the cache key, I5) an honest
fingerprint of the taxonomy too.
"""
from __future__ import annotations

import importlib
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Literal

from pydantic import BaseModel, Field, create_model

from .. import config
from ..schemas import Severity

_PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
QUOTE_MAX_CHARS = 300


@lru_cache(maxsize=None)
def get(name: str) -> ModuleType:
    try:
        return importlib.import_module(f"{__name__}.{name}")
    except ModuleNotFoundError as exc:
        raise ValueError(f"unknown domain pack '{name}'") from exc


def active() -> ModuleType:
    return get(config.domain_name())


def prompt(pack: ModuleType, filename: str) -> str:
    """Load prompts/<pack>/<filename>; verify it lists the whole taxonomy."""
    text = (_PROMPTS / pack.NAME / filename).read_text(encoding="utf-8")
    if filename.startswith("s2_"):
        keys = list(pack.FEATURE_AREAS) + list(pack.JOURNEY_STAGES)
        missing = [k for k in keys if k not in text]
        if missing:
            raise ValueError(f"prompt {pack.NAME}/{filename} does not mention: {missing}")
    return text


@lru_cache(maxsize=None)
def extraction_model(name: str) -> type[BaseModel]:
    """The stage-2 contract for a pack, generated from its taxonomy."""
    pack = get(name)

    fields: dict = {
        "issue": (str, Field(max_length=120, description="Short normalized problem statement.")),
        "feature_area": (Literal[tuple(pack.FEATURE_AREAS)], ...),
        "severity": (Severity, ...),
        # max_length is enforced by Ollama's grammar while the model writes, so
        # a quote cannot run into a repetition loop (seen with qwen3:4b).
        "quote": (str, Field(max_length=QUOTE_MAX_CHARS,
                             description="Copied verbatim from the text shown.")),
    }
    if pack.JOURNEY_STAGES:
        fields["journey_stage"] = (Literal[tuple(pack.JOURNEY_STAGES)], ...)
    point = create_model(f"PainPoint_{name}", **fields)
    return create_model(
        f"ExtractionResult_{name}",
        pain_points=(list[point], Field(default_factory=list)),
    )
