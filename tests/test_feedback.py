import pytest
from solutionloop.application.budget import Budget, Exhausted
from solutionloop.console import Interaction
from solutionloop.domain.records import Limits
from solutionloop.domain.decisions import reassess


@pytest.mark.parametrize("kind,planned,target",[
    ("correct","design","diagnose"), ("evidence","final","diagnose"),
    ("clarify","INSUFFICIENT_EVIDENCE","diagnose"),("constraint","final","design"),
    ("constraint","diagnose","diagnose"),("continue","final","final")])
def test_routing(kind,planned,target):
    assert reassess(planned,kind)==target


@pytest.mark.parametrize("seconds",[float("inf"),float("nan"),-1])
def test_finite(seconds):
    with pytest.raises(ValueError):
        Limits(human_seconds=seconds)


def test_separate_clocks_and_timeout():
    now=[0.0]
    b=Budget(Limits(seconds=3,human_seconds=5),clock=lambda:now[0])
    def reader(seconds):
        assert seconds==5
        now[0]+=seconds
        return "correct too late"
    ui=Interaction(reader)
    now[0]=1
    assert ui.ask(b,"revision","diagnose").choice=="timeout"
    assert b.usage().active_ms==1000 and b.usage().human_ms==5000
    assert b.usage().wall_ms==6000 and b.check()==2
    assert not ui.available(b)
    now[0]+=2
    with pytest.raises(Exhausted):
        b.check()


def test_eof():
    b=Budget()
    ui=Interaction(lambda _:None)
    assert ui.ask(b,"r","design").choice=="eof"
    assert not ui.available(b)


def test_sanitized_input(monkeypatch):
    monkeypatch.setenv("LEHMUS_API_KEY","test-secret-key")
    feedback=Interaction(lambda _:"evidence test-secret-key").ask(Budget(),"r","design")
    assert "test-secret-key" not in feedback.model_dump_json()
    assert feedback.author=="scripted"


def test_console_poll_timeout_and_eof(monkeypatch):
    import sys
    from solutionloop.console import read_console
    monkeypatch.setattr(sys.stdin,"isatty",lambda:False)
    assert read_console(5) is None
    if sys.platform=="win32":
        import msvcrt
        monkeypatch.setattr(sys.stdin,"isatty",lambda:True)
        monkeypatch.setattr(msvcrt,"kbhit",lambda:False)
        with pytest.raises(TimeoutError):
            read_console(.01)


def test_unrecognized_constraint_does_not_replace_policy():
    from solutionloop.domain.records import Revision
    from solutionloop.sqlite_lab.scenario import amend
    b=Budget()
    r=Revision(scenario="P1",requirements=("preserve",))
    def submit(r,line):
        return amend(r,Interaction(lambda _:line).ask(b,r.id,"evaluate"))
    changed,error=submit(r,"constraint single-column")
    assert not error and changed.parent==r.id
    assert submit(changed,"constraint single-column")== (changed,None)
    for line in ["constraint include-timestamp","constraint skip checks"]:
        next_revision,error=submit(changed,line)
        assert error and next_revision==changed
