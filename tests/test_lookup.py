import pytest
from solutionloop.sqlite_lab.fixtures import rows, expected, manifests, checksum
from solutionloop.sqlite_lab.scenario import Index
from solutionloop.sqlite_lab.verify import measure, compare, preflight
from solutionloop.application.budget import Budget


def test_regenerate():
    cases = manifests()
    assert len({c["seed"] for group in cases.values() for c in group}) == sum(map(len,cases.values()))
    data = list(rows(202,40000,12))
    assert len(data) == 40000 and len(expected(data)) == 12
    assert checksum(data) == checksum(list(rows(202,40000,12)))
    assert checksum(data) != checksum(list(rows(203,40000,12)))
    assert preflight(Budget()) == checksum(data)


@pytest.mark.parametrize("cols", [("customer_id",), ("customer_id","occurred_at")])
def test_private_references(cols):
    idx = Index(table="events",columns=cols)
    for group in manifests().values():
        for case in group:
            baseline, candidate = [measure(case, i, Budget()) for i in (None,idx)]
            assert compare(baseline, candidate) == ("pass","pass","pass")
            assert len(candidate["times"]) == len(baseline["times"]) == 5
            assert baseline["plan"] != candidate["plan"]


def test_wrong_index_and_order():
    case = manifests()["public"][0]
    base = measure(case,None,Budget())
    bad = measure(case,Index(table="events",columns=("kind",)),Budget())
    assert compare(base,bad) == ("pass","fail","pass")
    bad["rows"].reverse()
    assert compare(base,bad)[0] == "fail"
