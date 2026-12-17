"""The trusted inventory comes from intake, never from a returned result."""
from statistics import median
from typing import Literal

from pydantic import Field, model_validator

from .records import Binding, InvariantError, Outcome, Strict, Verification, require


class Inventory(Strict):
    partition: Literal["practice","scored"]
    development: tuple[str, ...]
    final: tuple[str, ...]
    scan_tables: tuple[str, ...] = ()  # Otherwise require index build measurements.

    @model_validator(mode="after")
    def distinct(self):
        all_cases = self.development + self.final
        require(self.development and self.final and len(set(all_cases)) == len(all_cases))
        return self


class Metric(Strict):
    times: tuple[int, ...] = Field(min_length=5,max_length=5)
    median_ns: int
    setup: int
    plan: tuple[str, ...] = Field(min_length=1)
    build: int | None = None
    scans: dict[str,int] | None = None

    @model_validator(mode="after")
    def valid(self):
        require(min(self.times)>0 and self.median_ns==median(self.times))
        require(self.setup>=0 and (self.build is None or self.build>=0))
        return self


class CaseResult(Strict):
    binding: Binding
    phase: Literal["development","final"]
    fixture: str
    outcomes: tuple[Outcome,Outcome,Outcome]
    baseline_candidate_ns: tuple[Metric,Metric] | None
    syntax_error: bool = False

    @model_validator(mode="after")
    def complete(self):
        if self.syntax_error:
            require(self.baseline_candidate_ns is None and self.outcomes==("fail","unknown","pass"))
        else:
            require(self.baseline_candidate_ns is not None)
        return self


def certify(inventory, key, phase, rows):
    """Derive check flags only from exact, validated baseline/candidate pairs."""
    require(phase in ("development","final"))
    # Revalidate typed results at the boundary, including unchecked model_copy updates.
    require(isinstance(rows,(list,tuple)) and all(isinstance(r,CaseResult) for r in rows))
    rows = [CaseResult.model_validate(r.model_dump()) for r in rows]
    expected = inventory.development if phase=="development" else inventory.final
    if (len(rows)!=len(expected) or any(row.binding!=key or row.phase!=phase or row.fixture!=fixture
            for row,fixture in zip(rows,expected))):
        raise InvariantError("certify","invalid_inventory","verification",
                             "exact ordered cases, phase and current binding required")
    for row in rows:
        if row.syntax_error:
            continue
        for metric in row.baseline_candidate_ns:
            if inventory.scan_tables:
                require(metric.build is None)
                if metric.scans is None:
                    require(row.outcomes[1]=="unknown")
                else:
                    require(set(metric.scans)==set(inventory.scan_tables) and min(metric.scans.values())>=0)
            else:
                require(metric.build is not None and metric.scans is None)
    def combine(values):
        return "fail" if "fail" in values else "unknown" if "unknown" in values else "pass"
    semantics,plan,constraints = map(combine,zip(*(r.outcomes for r in rows)))
    return Verification(binding=key,phase=phase,cases=expected,semantics=semantics,
                        plan=plan,constraints=constraints,timed=all(not r.syntax_error for r in rows))
