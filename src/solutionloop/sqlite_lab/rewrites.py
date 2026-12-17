"""Trusted case selection and comparison. Agent requests cannot select partitions."""
from collections import Counter
import hashlib
import json
from statistics import median

from .datasets import BASE, TABLES, generate
from .fixtures import ROOT
from .sandbox import run_worker
from ..domain.records import require
from ..domain.verification import CaseResult, Metric


def cases(name):
    manifest = json.loads((ROOT/"evaluation/rewrite_cases.json").read_text())[name]
    groups = {k:[(name,s,n) for s,n in v] for k,v in manifest.items()}
    keys = [c[1] for group in groups.values() for c in group]
    require(set(groups)=={"public","development","practice","scored"}
            and all(groups.values()) and len(keys)==len(set(keys)))
    return groups


def fingerprint(case):
    return hashlib.sha256(json.dumps([TABLES[case[0]],generate(case)]).encode()).hexdigest()


def oracle(case,rule):
    data = generate(case)
    if case[0]=="A1":
        if rule is None:
            return None
        require(rule in ("inclusive","exclusive"))
        return [[i] for i,start,end in data["memberships"]
                if start<=100 and (end is None or end>100 or (end==100 and rule=="inclusive"))]
    totals, sent = Counter(), Counter()
    for _,order,cents in data["lines"]:
        totals[order] += cents
    for _,order,when in data["dispatches"]:
        sent[order] += int(when is not None)
    return [[order,totals[order],sent[order]] for order, in data["orders"]]


def trial(case,sql,budget):
    result = run_worker(case,None,budget,query=BASE[case[0]] if sql is None else sql)
    if result.get("syntax"):
        return result
    result["median_ns"] = median(result["times"])
    return result


def assess(case,rule,base,candidate):
    if candidate.get("syntax"):
        return "fail","unknown","pass"
    truth = oracle(case,rule)
    names = ["id","total_cents","sent_count"] if case[0]=="J1" else ["id"]
    values = candidate["rows"]
    valid = (candidate["names"]==names and not candidate["overflow"]
             and all(type(v) is int for row in values for v in row)
             and sorted(values)==truth) if truth is not None else False
    semantics = "unknown" if truth is None else "pass" if valid else "fail"
    tables = ("lines","dispatches") if case[0]=="J1" else ("memberships",)
    if base["scans"] is None or candidate["scans"] is None:
        plan = "unknown"
    else:
        plan = "fail" if any(candidate["scans"][t]>base["scans"][t] for t in tables) else "pass"
    return semantics,plan,"pass"


def preflight(name,budget):
    case = cases(name)["public"][0]
    base = trial(case,None,budget)
    require(not base.get("syntax") and base["scans"] is not None)
    if name=="J1":
        require(assess(case,None,base,base)[0]=="fail")
    return fingerprint(case)


def verify_sql(name,rule,key,payload,phase,budget,partition):
    require(phase in ("development","final") and (name!="A1" or rule is not None))
    groups = cases(name)
    selected = groups["public"]+groups["development"] if phase=="development" else groups[partition]
    reports = []
    for case in selected:
        base = trial(case,None,budget)
        candidate = trial(case,payload.query,budget)
        result = assess(case,rule,base,candidate)
        syntax = candidate.get("syntax",False)
        metrics = None if syntax else tuple(Metric(times=tuple(r["times"]),median_ns=r["median_ns"],
            setup=r["setup"],plan=tuple(r["plan"]),scans=r["scans"]) for r in (base,candidate))
        reports.append(CaseResult(phase=phase,binding=key,fixture=fingerprint(case),
            outcomes=result,syntax_error=syntax,baseline_candidate_ns=metrics))
    return reports
