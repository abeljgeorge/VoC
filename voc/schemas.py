"""Agent contracts — the Pydantic models every LLM stage must return.

These models ARE the interface. The orchestrator never trusts raw model text;
it parses into one of these or the call counts as a failure (invariant I3).
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

# The stage-2 extraction contract is NOT defined here: it is generated per
# domain pack from the pack's taxonomy (voc/domains/__init__.py,
# extraction_model), so a new company or domain needs no schema code.

Severity = Literal["low", "medium", "high"]


# --- Stage 3: theme namer (local LLM) ---------------------------------------
class ThemeName(BaseModel):
    label: str = Field(max_length=60)
    summary: str = Field(max_length=200, description="Redacted; safe to send to cloud (I4).")


class SameProblem(BaseModel):
    """Pairwise check: do two themes describe the same problem? (D-109)"""
    same: bool


# --- Stage 5: churn classifier (local LLM, residual pass) -------------------
class ChurnJudgment(BaseModel):
    # Flag names come from the active pack's CHURN_FLAGS (validated by stage 5).
    flags: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


# --- Stage 6: roadmap recommender (cloud LLM, Groq) -------------------------
class Recommendation(BaseModel):
    title: str
    rationale: str
    theme_ids: list[str] = Field(description="Must reference real theme ids; validated post-hoc.")


class RoadmapResult(BaseModel):
    """List order IS the ranking."""
    recommendations: list[Recommendation] = Field(default_factory=list)


# --- Stage 7: critic / verifier (cloud LLM, Gemini) -------------------------
class CriticChecks(BaseModel):
    """Stage 7 asks one yes/no per criterion; code derives the Verdict (D-116).
    Vagueness is checked by code, not asked (D-119).
    Field order = answer order: the model reasons through each check in turn."""
    themes_match: bool = Field(description="the cited themes are about the problem the recommendation fixes")
    supported: bool = Field(description="every claim in the rationale is shown by the cited theme data")


class Verdict(BaseModel):
    verdict: Literal["approve", "reject"]
    reason: Optional[Literal["vague", "uncited", "unsupported"]] = None

    @model_validator(mode="after")
    def _reason_matches_verdict(self) -> "Verdict":
        if self.verdict == "reject" and self.reason is None:
            raise ValueError("a 'reject' verdict must include a reason")
        if self.verdict == "approve" and self.reason is not None:
            raise ValueError("an 'approve' verdict must not include a reason")
        return self
