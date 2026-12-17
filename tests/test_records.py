import pytest
from solutionloop.domain.records import *
from solutionloop.sqlite_lab.scenario import Index, Proposal


def test_frozen_roundtrip():
    r = Revision(scenario="P1", requirements=("ordered",))
    assert Revision.model_validate_json(r.model_dump_json()) == r
    with pytest.raises(ValueError):
        r.id = "changed"


@pytest.mark.parametrize("data", [
    {"extra": 1}, {"number": "1"}, {"number": 2}, {"requirements": ()},
    {"requirements": ("x",), "forbidden": ("x",)},
])
def test_bad_revision(data):
    with pytest.raises(ValueError):
        Revision(**({"scenario": "P1", "requirements": ("ordered",)} | data))


@pytest.mark.parametrize("columns", [[], ["id","id"], ["secret"], ["id","kind","occurred_at","customer_id"]])
def test_bad_index(columns):
    import json
    with pytest.raises(ValueError):
        Index.model_validate_json(json.dumps(dict(table="events", columns=columns)))


def test_invalid_dispositions():
    with pytest.raises(ValueError):
        Diagnosis(findings=())
    with pytest.raises(ValueError):
        Verdict(decision="accept", reasons=("ok",), checks=(), gaps=("missing",))
    with pytest.raises(ValueError):
        Proposal(index=None, effects="x", tradeoff="x", alternative="x", reason="x", evidence=())


def test_citations():
    e = Evidence(revision="r", source="plan", observation="SCAN")
    validate_refs((e.id,), [e], "r")
    for ids, revision in [((), "r"), (("bad",), "r"), ((e.id,), "old")]:
        with pytest.raises(ValueError):
            validate_refs(ids, [e], revision)


def test_alias_scope_and_completeness():
    current = {"V2C1":"a","V2C2":"b"}
    assert resolve_checks(("V2C2","V2C1"),current)==("b","a")
    for refs in [("V2C1",), ("V2C1","V2C1"), ("V1C1","V2C2"), ("a","b")]:
        with pytest.raises(ValueError):
            resolve_checks(refs,current)
    with pytest.raises(ValueError):
        resolve_checks(("V2C1","V2C2"),{"V2C1":"a","V2C2":"a"})


def test_current_assessments_only():
    from types import SimpleNamespace
    from solutionloop.application.budget import Budget
    from solutionloop.application.run import bind_evaluation
    key = Binding(revision="r",candidate="current",digest="a"*64,config="config")
    def record():
        return Verification(binding=key,phase="development",cases=("public","other"),
                            semantics="pass",plan="fail",constraints="pass",timed=True)
    a,b = record(),record()
    scope = SimpleNamespace(invocation=2,budget=Budget(),checks=[],check_refs={},log=lambda *args:None)
    scope.budget.charge("revisions")
    def bind(*refs):
        items = tuple(Assessment(ref=r,semantics="equal",plan="scan",constraints="within limits",
                                 timing="measurement available") for r in refs)
        answer = Evaluation(decision="redesign",checks=items,reasons=("scan",),gaps=())
        return bind_evaluation(answer,scope,key)
    with pytest.raises(InvariantError,match="missing_verification"):
        bind("V2C1")
    scope.checks = [a,b]
    scope.check_refs = {"V2C1":a.id,"V2C2":b.id}
    assert bind("V2C2","V2C1").checks==(b.id,a.id)
    for refs,category in [(("V2C1",),"missing_reference"),(("V2C1","V2C1"),"duplicate_reference"),
                          (("V1C1","V2C2"),"unknown_reference")]:
        with pytest.raises(InvariantError,match=category):
            bind(*refs)
    for change in (dict(phase="final"),dict(binding=key.model_copy(update={"candidate":"old"})),
                   dict(binding=key.model_copy(update={"revision":"old"}))):
        scope.checks[0] = a.model_copy(update=change)
        with pytest.raises(InvariantError,match="stale_check"):
            bind("V2C1","V2C2")
    scope.checks = [a,b]
    scope.check_refs = {"V2C1":b.id,"V2C2":a.id}
    with pytest.raises(InvariantError,match="incorrect_mapping"):
        bind("V2C1","V2C2")


@pytest.mark.parametrize("field",["ref","semantics","plan","constraints","timing"])
def test_partial_assessment_rejected(field):
    item = dict(ref="V1C1",semantics="equal",plan="scan",constraints="allowed",timing="measured")
    del item[field]
    with pytest.raises(ValueError):
        Assessment(**item)


def test_native_schemas():
    from typing import get_args
    from solutionloop.agents.schemas import contract, schema_for
    from solutionloop.domain.records import Role
    assert set(get_args(Role)) == {"diagnose","design","evaluate"}
    for role in get_args(Role):
        turn = schema_for(role,aliases=("V1C1",) if role=="evaluate" else ())
        fmt = contract(role,turn)["text"]["format"]
        assert fmt["strict"] and fmt["type"] == "json_schema"
        schema = fmt["schema"]
        for obj in [schema, *schema.get("$defs", {}).values()]:
            if "properties" in obj:
                assert obj["additionalProperties"] is False
                assert set(obj["required"]) == set(obj["properties"])
