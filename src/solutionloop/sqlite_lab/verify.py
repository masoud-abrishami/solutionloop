"""Trusted P1 checks. Only public observations and aggregate status leave this module."""
from statistics import median

from .fixtures import checksum, expected, manifests, rows
from ..domain.verification import CaseResult, Metric, Inventory
from .sandbox import run_worker
from ..domain.records import require


def measure(case, index, budget):
    result = run_worker(case,index,budget)
    data = list(rows(**case))
    result["hash"] = checksum(data)
    result["oracle"] = expected(data)
    result["requested"] = list(index.columns) if index else []
    result["median_ns"] = median(result["times"])
    budget.check()
    return result


def compare(base, candidate):
    require(base["hash"] == candidate["hash"] and "SCAN events" in base["plan"])
    require(base["rows"] == base["oracle"] and base["names"] == ["id","kind","occurred_at"])
    correct = candidate["names"] == base["names"] and candidate["rows"] == base["oracle"]
    plan = candidate["plan"]
    if any(p.startswith("SCAN events") for p in plan):
        access = "fail"
    elif any(p.startswith("SEARCH events USING ") and "INDEX trial_idx " in p for p in plan):
        access = "pass"
    else:
        access = "unknown"
    allowed = candidate["columns"] and candidate["columns"] == candidate["requested"]
    return ("pass" if correct else "fail", access, "pass" if allowed else "fail")


def preflight(budget):
    base = measure(manifests()["public"][0],None,budget)
    compare(base,base)
    return base["hash"]


def inventory(name, partition):
    from . import rewrites
    if name=="P1":
        groups = manifests()
        def fingerprint(case):
            return checksum(list(rows(**case)))
    else:
        groups = rewrites.cases(name)
        fingerprint = rewrites.fingerprint
    from .datasets import TABLES
    return Inventory(partition=partition,scan_tables=tuple(TABLES.get(name,{})),
        development=tuple(map(fingerprint,groups["public"]+groups["development"])),
        final=tuple(map(fingerprint,groups[partition])))


def verify(key, index, phase, budget, partition, constraints=()):
    require(phase in ("development","final"))
    partitions = manifests()
    cases = (partitions["public"] + partitions["development"] if phase == "development"
             else partitions[partition])
    reports = []
    for case in cases:
        base = measure(case,None,budget)
        trial = measure(case,index,budget)
        outcomes = compare(base,trial)
        for constraint in constraints:
            require(constraint in ("single-column","include-timestamp"))
            columns = trial["columns"]
            if ((constraint=="single-column" and len(columns)!=1) or
                    (constraint=="include-timestamp" and "occurred_at" not in columns)):
                outcomes = (*outcomes[:2],"fail")
        metrics = tuple(Metric(times=tuple(r["times"]),median_ns=r["median_ns"],
            setup=r["setup"],build=r["build"],plan=tuple(r["plan"])) for r in (base,trial))
        reports.append(CaseResult(phase=phase,binding=key,fixture=base["hash"],
                                  baseline_candidate_ns=metrics,outcomes=outcomes))
    return reports
