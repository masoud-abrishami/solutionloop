"""Independent inventory, proof completeness and visibility boundaries."""
import json
from types import SimpleNamespace
import pytest
from pydantic import ValidationError

from solutionloop.application.evidence import CitationError, Observations
from solutionloop.domain.records import Binding, Diagnosis, Evidence, Finding, InvariantError
from solutionloop.domain.verification import CaseResult, Inventory, Metric, certify
from solutionloop.sqlite_lab.verify import inventory


KEY = Binding(revision="r",candidate="c",digest="a"*64,config="config")
PLAN = Inventory(partition="practice",development=("public","other"),final=("sealed",))
SAMPLE = Metric(times=(1,2,3,4,5),median_ns=3,setup=1,build=0,plan=("scan",))


def report(case):
    return CaseResult(binding=KEY,phase="development",fixture=case,
        outcomes=("pass","pass","pass"),baseline_candidate_ns=(SAMPLE,SAMPLE))


def test_exact_inventory_before_aggregation():
    rows = [report(name) for name in PLAN.development]
    assert certify(PLAN,KEY,"development",rows).outcome=="pass"
    for names in [[],["public"],["public","public"],["public","sealed"],
                  ["public","other","unknown"],["other","public"]]:
        with pytest.raises(InvariantError):
            certify(PLAN,KEY,"development",[report(n) for n in names])
    for change in (dict(phase="final"),dict(binding=KEY.model_copy(update={"digest":"b"*64})),
                   dict(binding=KEY.model_copy(update={"revision":"old"})),
                   dict(binding=KEY.model_copy(update={"config":"wrong"}))):
        with pytest.raises(InvariantError):
            certify(PLAN,KEY,"development",[rows[0].model_copy(update=change),rows[1]])
    with pytest.raises(ValueError):
        Inventory(partition="practice",development=("public",),final=("public",))
    with pytest.raises(ValueError):
        certify(PLAN,KEY,"development",SimpleNamespace(timed=True,outcome="pass"))


def test_measurements_mandatory_even_for_a_positive_claim():
    row = report("sealed").model_copy(update={"phase":"final"})
    assert certify(PLAN,KEY,"final",[row]).timed
    missing_build=(SAMPLE.model_copy(update={"build":None}),SAMPLE)
    with pytest.raises(ValueError):
        certify(PLAN,KEY,"final",[row.model_copy(update={"baseline_candidate_ns":missing_build})])
    with pytest.raises(ValueError):
        certify(PLAN.model_copy(update={"scan_tables":("lines",)}),KEY,"final",[row])
    for metrics in (None,(SAMPLE,SAMPLE.model_copy(update={"times":(1,2,3,4,0)})),
                    (SAMPLE.model_copy(update={"median_ns":22}),SAMPLE)):
        with pytest.raises(ValidationError):
            certify(PLAN,KEY,"final",[row.model_copy(update={"baseline_candidate_ns":metrics})])
    with pytest.raises(ValueError):
        Metric(times=(1,2),median_ns=1,setup=0,plan=("scan",))
    failed = row.model_copy(update=dict(outcomes=("fail","unknown","pass"),
                                        syntax_error=True,baseline_candidate_ns=None))
    assert certify(PLAN,KEY,"final",[failed]).outcome=="fail"


@pytest.mark.parametrize("name",["P1","J1","A1"])
def test_separate_inventory(name):
    practice,scored = [inventory(name,mode) for mode in ("practice","scored")]
    assert practice.development==scored.development and set(practice.final).isdisjoint(scored.final)
    fake=[report(c).model_copy(update={"phase":"final"}) for c in practice.final]
    with pytest.raises(InvariantError):
        certify(scored,KEY,"final",fake)


def test_handles_never_reassigned_or_repaired():
    ledger=Observations(lambda *args:None)
    def cite(*refs):
        return ledger.resolve(Diagnosis(findings=(Finding(claim="claim",uncertainty="limits",
                                                          evidence=refs),)))
    ledger.begin("a",[])
    old=Evidence(revision="a",source="plan",observation=json.dumps(["scan"]))
    assert ledger.issue(old)["id"]=="O1"
    with pytest.raises(ValueError):
        ledger.issue(old)
    ledger.begin("b",[])
    current=Evidence(revision="b",source="schema",observation="[]",derived_from=old.id)
    assert ledger.issue(current)["id"]=="O2"
    assert cite("O2").findings[0].evidence==(current.id,)
    for ref in ("O1","O99","O2 ","o2",current.id,"V1C1"):
        with pytest.raises(CitationError) as err:
            cite(ref)
        assert not err.value.eligible
    with pytest.raises(CitationError) as err:
        cite("O3")
    assert err.value.eligible
    with pytest.raises(InvariantError,match="duplicate_reference"):
        cite("O2","O2")
    with pytest.raises(ValueError):
        ledger.begin("b",[old])
