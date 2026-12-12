"""Pydantic contracts. Agents refer to evidence by source id only."""
from typing import Literal, Optional, TypedDict

from pydantic import BaseModel, Field


class Source(BaseModel):
    id: str
    url: str
    title: str
    snippet: str


class Signal(BaseModel):
    found: bool = Field(description="True only if a real, dated funding/hiring/launch event is in the sources")
    fresh: bool = Field(description="True if the event happened within the freshness window")
    company: str
    domain: Optional[str] = Field(None, description="Company website domain, e.g. acme.com, if in sources")
    signal_type: Literal["funding", "hiring", "launch", "none"]
    summary: str = Field(description="One line, e.g. 'Raised $5M Series A led by X'")
    date: Optional[str] = None
    source_ids: list[str]


class AccountBrief(BaseModel):
    company: str
    what_they_do: str
    stage_and_size: str
    recent_events: list[str]
    likely_pains: list[str]
    source_ids: list[str]


class RubricLine(BaseModel):
    criterion: str
    points: int
    reason: str


class RubricScore(BaseModel):
    lines: list[RubricLine]


class FitScore(BaseModel):
    score: int
    tier: Literal["hot", "warm", "cold"]
    reasons: list[str]


class EmailDraft(BaseModel):
    subject: str
    body: str


class Claim(BaseModel):
    text: str
    supported: bool
    source_id: Optional[str] = None
    note: Optional[str] = None


class Verification(BaseModel):
    claims: list[Claim]
    revised_body: str
    confidence: int = 0


class GraphState(TypedDict, total=False):
    company: str
    sender: dict
    inject_test_claim: bool
    sources: list[Source]
    signal: Signal
    brief: AccountBrief
    fit: FitScore
    draft: EmailDraft
    verification: Verification
    errors: list[str]


MODELS = {
    "signal": Signal,
    "brief": AccountBrief,
    "fit": FitScore,
    "draft": EmailDraft,
    "verification": Verification,
}
