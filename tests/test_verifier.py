"""Trusted offline preflight only. Never import these references from an agent."""
import pytest
from solutionloop.application.budget import Budget, Exhausted
from solutionloop.domain.records import Limits
from solutionloop.sqlite_lab.rewrites import cases, generate, oracle, trial, assess, fingerprint

JOIN = """SELECT o.id,
 coalesce((select sum(l.cents) from lines l where l.order_id=o.id),0) AS total_cents,
 (select count(d.sent_at) from dispatches d where d.order_id=o.id) AS sent_count
 FROM orders o"""
MEMBER = "SELECT id FROM memberships WHERE starts_day <= 100 AND (ends_day IS NULL OR ends_day {} 100)"


@pytest.mark.parametrize("name,rule,sql", [
    ("J1",None,JOIN), ("A1","inclusive",MEMBER.format(">=")), ("A1","exclusive",MEMBER.format(">"))])
def test_reference(name,rule,sql):
    hashes=set()
    for group in cases(name).values():
        for case in group:
            assert fingerprint(case)==fingerprint(case)
            assert fingerprint(case) not in hashes
            hashes.add(fingerprint(case))
            base = trial(case,None,Budget())
            candidate = trial(case,sql,Budget())
            assert assess(case,rule,base,candidate)==("pass","pass","pass")
            assert len(candidate["times"])==5


def test_join_defect_and_oracle():
    case = cases("J1")["public"][0]
    data = generate(case)
    assert list(map(len,data.values()))==[200,600,300]
    truth = oracle(case,None)
    assert truth[:4]==[[1,200,2],[2,0,0],[3,0,1],[4,50,0]]
    base = trial(case,None,Budget())
    assert assess(case,None,base,base)[0]=="fail"
    assert assess(case,None,base,trial(case,JOIN.replace("sum(l.cents)","sum(distinct l.cents)"),Budget()))[0]=="fail"
    ok = trial(case,JOIN,Budget())
    ok["rows"].reverse()
    assert assess(case,None,base,ok)[0]=="pass"
    ok["rows"][0][1] = float(ok["rows"][0][1])
    assert assess(case,None,base,ok)[0]=="fail"
    ok["rows"].append(ok["rows"][0])
    assert assess(case,None,base,ok)[0]=="fail"


def test_excess_scans():
    case = cases("J1")["public"][0]
    base = trial(case,None,Budget())
    extra = trial(case,JOIN+" WHERE (SELECT COUNT(*) FROM lines more)>=0",Budget())
    assert assess(case,None,base,extra)==("pass","fail","pass")


def test_unknown_rule():
    case = cases("A1")["public"][0]
    assert oracle(case,None) is None
    assert oracle(case,"inclusive")!=oracle(case,"exclusive")
    with pytest.raises(ValueError):
        oracle(case,"guess")


@pytest.mark.parametrize("sql",[
    "DELETE FROM orders", "ATTACH ':memory:' AS b", "PRAGMA table_list",
    "SELECT * FROM orders; SELECT 1", "SELECT * FROM sqlite_schema",
    "SELECT load_extension('x')", "SELECT randomblob(10000000)", "SELECT * FROM pragma_table_info('lines')",
    "WITH a AS (SELECT id FROM orders) DELETE FROM orders WHERE id in a",
    "SELECT printf('%1000000000s','x')", "SELECT readfile('private')"])
def test_worker_denial(sql):
    with pytest.raises(ValueError):
        trial(cases("J1")["public"][0],sql,Budget())


@pytest.mark.parametrize("limit",[dict(rows=2),dict(size=5),dict(sql_seconds=0.00001),dict(seconds=0.005)])
def test_worker_limits(limit):
    with pytest.raises(Exhausted):
        trial(cases("J1")["public"][0],JOIN,Budget(Limits(**limit)))


def test_expensive_execution():
    with pytest.raises(Exhausted):
        trial(cases("J1")["public"][0],"SELECT count(*) FROM lines a, lines b, lines c, lines d",
              Budget(Limits(sql_seconds=0.15)))
