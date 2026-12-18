"""Domain packs — everything that changes between subject areas, as config.

A pack is a module in this package exposing:

    NAME: str                          # also the prompts/<NAME>/ folder
    COMPANY: str | None                # company under study (None = n/a)
    FEATURE_AREAS: dict[str, str]      # taxonomy key -> description
    JOURNEY_STAGES: dict[str, str]     # key -> description; {} = not tagged
    SOURCE_WEIGHTS: dict[str, float]   # source -> evidence confidence (0..1)
    CHURN_FLAGS: list[str]             # attrition signals (stage 5)
    SIGNAL_KEYWORDS / SIGNAL_DEFINITIONS / SIGNAL_SKIP   # optional, stage 5 (D-111)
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
def extraction_model(name: str, scope_gate: bool | None = None) -> type[BaseModel]:
    """The stage-2 contract for a pack, generated from its taxonomy.
    scope_gate: add the `in_scope` field (default: the pack's SCOPE_GATE)."""
    pack = get(name)
    if scope_gate is None:
        scope_gate = getattr(pack, "SCOPE_GATE", False)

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
    result_fields: dict = {}
    if scope_gate:
        # Asked FIRST (field order = generation order): the model commits to
        # "is this in scope at all?" before it may list anything (D-103).
        result_fields["in_scope"] = (bool, Field(description=
            "true only if the text is about the pack's subject; if false, pain_points is empty"))
    result_fields["pain_points"] = (list[point], Field(default_factory=list))
    suffix = "_gated" if scope_gate else ""
    return create_model(f"ExtractionResult_{name}{suffix}", **result_fields)


def s2_variant(pack: ModuleType, source: str) -> tuple[str, bool]:
    """(prompt file, scope gate) for one source. Packs can give different
    text types their own prompt via S2_VARIANTS = {source: (file, gate)};
    anything not listed uses s2_extract.md with the pack's SCOPE_GATE (D-103)."""
    v = getattr(pack, "S2_VARIANTS", {}).get(source)
    return v if v else ("s2_extract.md", getattr(pack, "SCOPE_GATE", False))


def s2_variants(pack: ModuleType) -> list[tuple[str, bool]]:
    """Every distinct (prompt file, gate) the pack uses, default first."""
    out = [("s2_extract.md", getattr(pack, "SCOPE_GATE", False))]
    for v in getattr(pack, "S2_VARIANTS", {}).values():
        if v not in out:
            out.append(v)
    return out


def accepted_pain_points(result) -> list:
    """The pain points to keep from an extraction result: none if the model
    said the text is out of scope (scope gate), else all of them."""
    if getattr(result, "in_scope", True) is False:
        return []
    return list(result.pain_points)


def stage_for(pack: ModuleType, feature_area: str, stage: str | None) -> str | None:
    """The journey stage to store: the pack's fixed stage for this failure mode
    (STAGE_FOR_AREA, D-108) if it has one, else the model's answer."""
    return getattr(pack, "STAGE_FOR_AREA", {}).get(feature_area, stage)


def excluded(pack: ModuleType, issue: str) -> bool:
    """True if the pack says this pain point is not one (EXCLUDE_ISSUE, D-114)."""
    import re
    pat = getattr(pack, "EXCLUDE_ISSUE", None)
    return bool(pat and re.search(pat, issue or "", re.I))
