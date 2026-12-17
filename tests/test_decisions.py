import pytest
from solutionloop.application.budget import Budget, Exhausted
from solutionloop.domain.decisions import *
from solutionloop.domain.records import Verification, Binding


@pytest.mark.parametrize("counter", ["models","tools","revisions"])
def test_boundary(counter):
    b = Budget()
    for _ in range(getattr(b.limits, counter)):
        b.charge(counter)
    b.check()
    with pytest.raises(Exhausted):
        b.charge(counter)


def test_deadline():
    now = [0]
    b = Budget(clock=lambda: now[0])
    now[0] = 300
    with pytest.raises(Exhausted):
        b.check()


@pytest.mark.parametrize("src,dst,cost", [
    ("intake","diagnose",0), ("diagnose","design",0), ("design","evaluate",0),
    ("evaluate","diagnose",1), ("evaluate","design",1), ("design","diagnose",1),
    ("design","design",1), ("diagnose","diagnose",1), ("evaluate","final",0)])
def test_steps(src,dst,cost):
    assert revision_cost(src,dst) == cost


def test_illegal_steps():
    for src,dst in [("intake","design"), ("diagnose","final"), ("final","design")]:
        with pytest.raises(ValueError):
            revision_cost(src,dst)


def test_gates():
    b = Budget()
    for _ in range(18):
        b.charge("models")
    key = Binding(revision="r", candidate="c", digest="a"*64, config="v1")
    def check(phase, **changes):
        return Verification(**(dict(binding=key, phase=phase, cases=("case-"+phase,),
                                    semantics="pass", plan="pass", constraints="pass",
                                    timed=True) | changes))
    dev, final = check("development"), check("final")
    assert finish(key, dev, final, True) == "VALIDATED"
    assert finish(key, dev, check("final", plan="fail"), True) == "REJECTED"
    assert finish(key, dev, check("final", timed=False), True) == "INCONCLUSIVE"
    for bad in [check("development", semantics="fail"), check("development", plan="unknown"),
                check("development", constraints="fail"), final]:
        with pytest.raises(ValueError):
            finish(key,bad,final,True)
    with pytest.raises(ValueError):
        finish(key,dev,final,False)
    with pytest.raises(ValueError):
        finish(key.model_copy(update={"revision":"old"}),dev,final,True)


def test_override():
    assert route("accept","fail") == "design"
    assert route("accept","unknown") == "INSUFFICIENT_EVIDENCE"
    assert route("rediagnose","fail") == "diagnose"
    assert route("accept","pass") == "final"
    assert failure_status(unsafe=True, expired=True) == "FAILED"
    assert failure_status(unsafe=False, expired=True) == "BUDGET_EXHAUSTED"


def test_candidate_lifecycle():
    assert lifecycle("proposed","checked") == "checked"
    assert lifecycle("checked","frozen") == "frozen"
    assert lifecycle("frozen","accepted") == "accepted"
    for pair in [("proposed","accepted"), ("superseded","checked"),
                 ("rejected","accepted"), ("accepted","frozen")]:
        with pytest.raises(ValueError):
            lifecycle(*pair)
