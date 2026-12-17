"""Strict domain values. Only the application assigns record identities."""
from datetime import datetime, timezone
from typing import Annotated, Generic, Literal, TypeVar
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints, model_validator

Text = Annotated[str, Field(min_length=1, max_length=2048)]
# Citations are opaque. Do not normalize even whitespace before exact lookup.
Reference = Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=2048)]
Role = Literal["diagnose", "design", "evaluate"]
Status = Literal["VALIDATED", "FAILED", "REJECTED", "INCONCLUSIVE",
                 "INSUFFICIENT_EVIDENCE", "BUDGET_EXHAUSTED"]
Outcome = Literal["pass", "fail", "unknown"]
T = TypeVar("T")


class InvariantError(ValueError):
    """Labels are application constants, never interpolated provider values."""
    def __init__(self, validator, category, path, invariant):
        super().__init__(category)
        self.detail = dict(validator=validator, category=category, path=path, invariant=invariant)


def require(ok):
    if not ok:
        raise ValueError("contract violation")


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid", str_strip_whitespace=True)


class Record(Strict):
    schema_version: Literal[1] = 1
    id: str = Field(default_factory=lambda: uuid4().hex)
    created_utc: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Scenario(Strict, Generic[T]):
    scenario: Text
    version: int = Field(gt=0)
    symptom: Text
    requirements: tuple[Text, ...] = Field(min_length=1)
    baseline: T
    seed: int
    checksum: str = Field(pattern="^[a-f0-9]{64}$")
    allowed: tuple[Text, ...] = Field(min_length=1)
    performance: Text
    unknowns: tuple[Text, ...] = ()


class Revision(Record):
    scenario: Text
    requirements: tuple[Text, ...] = Field(min_length=1)
    forbidden: tuple[Text, ...] = ()
    number: int = Field(default=1, ge=1)
    parent: Text | None = None
    feedback: tuple[Text, ...] = ()
    notes: tuple[Text, ...] = ()
    constraints: tuple[Text, ...] = ()
    clarification: Text | None = None

    @model_validator(mode="after")
    def consistent(self):
        require((self.number == 1) == (self.parent is None))
        require(set(self.requirements).isdisjoint(self.forbidden))
        return self


class Evidence(Record):
    revision: Text
    source: Text
    observation: str = Field(max_length=16384)
    success: bool = True
    truncated: bool = False
    derived_from: Text | None = None
    preview_input: dict[str,JsonValue] | None = None


class HumanFeedback(Record):
    revision: Text
    stage: Role
    author: Literal["operator","scripted"]
    choice: Literal["continue","timeout","eof","submit","invalid"]
    kind: Literal["continue","evidence","correct","clarify","constraint"]
    content: str = Field(max_length=500)
    wait_ms: int = Field(ge=0)


def validate_refs(ids, available, revision, path="result.evidence"):
    known = {e.id:e for e in available}
    if not ids:
        category = "missing_reference"
    elif len(set(ids)) != len(ids):
        category = "duplicate_reference"
    elif not set(ids) <= known.keys():
        category = "unknown_reference"
    elif any(known[i].revision != revision for i in ids):
        category = "stale_reference"
    elif any(not known[i].success for i in ids):
        category = "failed_observation"
    else:
        return
    raise InvariantError("validate_refs",category,path,"unique current successful evidence only")


def verification_alias(invocation, ordinal):
    return f"V{invocation}C{ordinal}"


def resolve_checks(ids, mapping):
    if not mapping:
        category = "missing_verification"
    elif len(set(ids)) != len(ids):
        category = "duplicate_reference"
    elif not set(ids) <= mapping.keys():
        category = "unknown_reference"
    elif set(ids) != mapping.keys():
        category = "missing_reference"
    elif len(set(mapping.values())) != len(mapping):
        category = "ambiguous_mapping"
    else:
        return tuple(mapping[i] for i in ids)
    raise InvariantError("resolve_checks",category,"result.checks",
                         "cite each current development check exactly once")


class Finding(Strict):
    claim: Text
    evidence: tuple[Reference, ...] = Field(min_length=1)
    uncertainty: Text


class Diagnosis(Strict):
    findings: tuple[Finding, ...] = Field(min_length=1)


class Gap(Strict):
    gap: Text
    reason: Text
    evidence: tuple[Reference, ...] = Field(min_length=1)


class DesignGap(Gap):
    disposition: Literal["investigate","blocked"]


class Candidate(Record, Generic[T]):
    revision: Text
    diagnosis: Text
    prior: Text | None
    payload: T
    digest: str = Field(pattern="^[0-9a-f]{64}$")


class Binding(Strict):
    revision: Text
    candidate: Text
    digest: str = Field(pattern="^[0-9a-f]{64}$")
    config: Text


class Verification(Record):
    binding: Binding
    phase: Literal["development","final"]
    cases: tuple[Text, ...] = Field(min_length=1)
    semantics: Outcome
    plan: Outcome
    constraints: Outcome
    timed: bool

    @property
    def outcome(self):
        checks = (self.semantics, self.plan, self.constraints)
        if "fail" in checks:
            return "fail"
        return "unknown" if "unknown" in checks or not self.timed else "pass"


class Assessment(Strict):
    ref: Reference
    semantics: Text
    plan: Text
    constraints: Text
    timing: Text


class Recommendation(Strict):
    decision: Literal["accept","rediagnose","redesign","insufficient"]
    reasons: tuple[Text, ...] = Field(min_length=1)
    gaps: tuple[Text, ...]

    @model_validator(mode="after")
    def coherent(self):
        require(self.decision != "accept" or not self.gaps)
        require(self.decision != "insufficient" or self.gaps)
        return self


class Evaluation(Recommendation):
    checks: tuple[Assessment, ...] = Field(min_length=1)


class Verdict(Recommendation):
    checks: tuple[Reference, ...] = Field(min_length=1)


class Turn(Strict, Generic[T]):
    kind: Literal["continue","finish"]
    result: T | None

    @model_validator(mode="after")
    def complete(self):
        require((self.kind == "finish") == (self.result is not None))
        return self


class View(Strict):
    role: Role
    problem: dict[str, JsonValue]
    observations: tuple[dict[str, JsonValue], ...]
    diagnosis: Diagnosis | None = None
    candidate: dict[str, JsonValue] | None = None
    reassessment: dict[str, JsonValue] | None = None
    remaining: dict[str, int]


class Limits(Strict):
    provider_seconds: float = Field(default=60,gt=0,le=300,allow_inf_nan=False)
    human_seconds: float = Field(default=300,ge=0,allow_inf_nan=False)
    models: int = Field(default=18, ge=0, le=18)
    tools: int = Field(default=30, ge=0, le=30)
    revisions: int = Field(default=2, ge=0, le=2)
    seconds: float = Field(default=300, gt=0, le=300)
    sql_seconds: float = Field(default=2, gt=0, le=2)
    rows: int = Field(default=200000, gt=0, le=200000)
    size: int = Field(default=33554432, gt=0, le=33554432)


class Usage(Strict):
    human_ms: int = 0
    wall_ms: int = 0
    models: int
    tools: int
    revisions: int
    active_ms: int
    tokens: int | None


class RunEvent(Record):
    run_id: Text
    sequence: int
    stage: Text
    kind: Text
    details: dict[str, JsonValue]
    usage: Usage


class RunResult(Record):
    run_id: Text
    status: Status
    reason: Text
    usage: Usage
    candidate_id: str | None
    revision: str | None
    evidence: tuple[str, ...]
    checks: tuple[str, ...]
    gaps: tuple[str, ...]
