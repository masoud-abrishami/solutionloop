import sqlite3
import pytest
from solutionloop.sqlite_lab.sandbox import restrict, run_worker
from solutionloop.sqlite_lab.scenario import Index
from solutionloop.application.budget import Budget, Exhausted
from solutionloop.domain.records import Limits
from solutionloop.sqlite_lab.fixtures import manifests
from solutionloop.sqlite_lab.verify import measure


@pytest.mark.parametrize("statement", ["DELETE FROM events", "ATTACH ':memory:' AS b",
    "PRAGMA database_list","SELECT * FROM sqlite_schema","SELECT load_extension('x')",
    "SELECT * FROM events; SELECT 1","CREATE TABLE extra(x)"])
def test_authorizer(statement):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE events(id INTEGER)")
        restrict(db)
        with pytest.raises(sqlite3.Error):
            db.execute(statement)
    finally:
        db.close()


@pytest.mark.parametrize("limit", [dict(rows=1),dict(size=1),dict(sql_seconds=0.000001)])
def test_limits(limit):
    with pytest.raises(Exhausted):
        measure(manifests()["public"][0],None,Budget(Limits(**limit)))


def test_injection():
    with pytest.raises(ValueError):
        Index(table="events", columns=("id); DROP TABLE events",))


def test_worker_environment_and_cleanup(monkeypatch):
    import subprocess
    from pathlib import Path
    real_run = subprocess.run
    directories = []
    monkeypatch.setenv("LEHMUS_API_KEY","isolated-sentinel")
    def observe(*args,**kwargs):
        assert not kwargs["shell"]
        assert "LEHMUS_API_KEY" not in kwargs["env"]
        assert b"isolated-sentinel" not in kwargs["input"]
        directories.append(Path(kwargs["cwd"]))
        return real_run(*args,**kwargs)
    monkeypatch.setattr(subprocess,"run",observe)
    case = manifests()["public"][0]
    measure(case,None,Budget())
    with pytest.raises(Exhausted):
        measure(case,None,Budget(Limits(sql_seconds=0.000001)))
    assert len(set(directories))==2 and all(not p.exists() for p in directories)


def test_parent_cancels_worker_and_removes_copies(monkeypatch):
    import subprocess
    from pathlib import Path
    from solutionloop.sqlite_lab.rewrites import cases, trial
    processes = []
    real = subprocess.Popen
    def observe(*args,**kwargs):
        assert set(kwargs["env"]) <= {"SystemRoot","WINDIR"}
        worker = real(*args,**kwargs)
        processes.append((worker,Path(kwargs["cwd"])))
        return worker
    monkeypatch.setattr(subprocess,"Popen",observe)
    with pytest.raises(Exhausted):
        trial(cases("J1")["public"][0],"SELECT count(*) FROM lines a, lines b, lines c, lines d",
              Budget(Limits(seconds=0.4)))
    assert len(processes)==1
    worker,path = processes[0]
    assert worker.poll() is not None and not path.exists()


def test_no_partial_success_or_extra_statements():
    from solutionloop.sqlite_lab.rewrites import cases,trial,assess
    case = cases("A1")["public"][0]
    base = trial(case,None,Budget())
    excess = trial(case,"SELECT a.id FROM memberships a, memberships b",Budget())
    assert excess["overflow"] and assess(case,"inclusive",base,excess)[0]=="fail"
    with pytest.raises(ValueError):
        trial(case,"SELECT * FROM memberships; DELETE FROM memberships",Budget())
    assert trial(case,"SELECT id FROM",Budget())=={"syntax":True}
