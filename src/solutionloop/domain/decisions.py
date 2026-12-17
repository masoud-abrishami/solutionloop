from .records import require, InvariantError


def lifecycle(current, target):
    allowed = {
        "proposed": {"checked"},
        "checked": {"superseded", "rejected", "frozen"},
        "frozen": {"accepted", "rejected"},
    }
    require(target in allowed.get(current, ()))
    return target


def revision_cost(source, target):
    edges = {
        "intake": {"diagnose"},
        "diagnose": {"diagnose", "design"},
        "design": {"design", "diagnose", "evaluate"},
        "evaluate": {"evaluate", "diagnose", "design", "final"},
    }
    require(target in edges.get(source, ()))
    order = ("intake", "diagnose", "design", "evaluate", "final")
    return int(order.index(target) <= order.index(source))


def route(decision, outcome):
    require(outcome in ("pass", "unknown", "fail"))
    require(decision in ("accept", "rediagnose", "redesign", "insufficient"))
    if decision == "rediagnose":
        return "diagnose"
    if decision == "insufficient" or outcome == "unknown":
        return "INSUFFICIENT_EVIDENCE"
    if decision == "redesign" or outcome == "fail":
        return "design"
    return "final"


def freeze(key, dev, accepted):
    if not (accepted and dev.binding == key and dev.phase == "development"
            and dev.outcome == "pass"):
        raise InvariantError("freeze","invalid_development_gate","development",
                             "current development checks and explicit acceptance required")


def finish(key, dev, final, accepted):
    freeze(key, dev, accepted)
    if final.binding != key or final.phase != "final":
        raise InvariantError("finish","stale_check","final.binding","sealed binding and phase must match")
    if not set(dev.cases).isdisjoint(final.cases):
        raise InvariantError("finish","case_overlap","final.cases","final cases must be disjoint")
    return {"fail":"REJECTED", "unknown":"INCONCLUSIVE", "pass":"VALIDATED"}[final.outcome]


def failure_status(*, unsafe, expired):
    return "BUDGET_EXHAUSTED" if expired and not unsafe else "FAILED"


def reassess(planned,kind):
    if kind=="continue":
        return planned
    if kind=="constraint" and planned!="diagnose":
        return "design"
    return "diagnose"
