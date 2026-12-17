import argparse
import asyncio
import logging
from hashlib import sha256
import os
import json

from .agents.responses import check_schemas, configuration, client_for, DEFAULT_TIMEOUT
from .application.budget import Budget
from .application.run import run
from .domain.records import Limits
from .history import History, sanitized
from .sqlite_lab.fixtures import ROOT as SOURCE
from .sqlite_lab.scenario import load, amend
from .console import Interaction
from .sqlite_lab.tools import Tools
from .sqlite_lab.verify import inventory, preflight, verify
from .sqlite_lab import rewrites


ROOT = SOURCE


def configuration_record(model,limits):
    """Fingerprint reviewed code and inputs without reading runtime directories."""
    import sqlite3
    import sys
    from importlib.metadata import version
    from .agents.adk import PARALLEL_TOOL_CALLS
    paths = [SOURCE/"requirements.txt",SOURCE/"pyproject.toml"]
    paths.extend((SOURCE/"src"/"solutionloop").rglob("*.py"))
    paths.extend(SOURCE/"scenarios"/name for name in ("P1.json","J1.json","A1.json"))
    paths.extend(SOURCE/"evaluation"/name for name in
                 ("p1_cases.json","rewrite_cases.json","scoring.py","rubric.md"))
    digest = sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(SOURCE).as_posix().encode()+b"\0")
        digest.update(sha256(path.read_bytes()).digest())
    return dict(model=model,python=sys.version,sqlite=sqlite3.sqlite_version,limits=limits.model_dump(),
        source_hash=digest.hexdigest(),check_version=2,
        versions={n:version(n) for n in ("google-adk","openai","pydantic")},
        settings=dict(store=False,retries=0,timeout=limits.provider_seconds,structured="native",
                      parallel_tool_calls=PARALLEL_TOOL_CALLS,semantic_corrections=1))


async def practice(client,model,root,limits=Limits(),scenario="P1",interaction=None):
    return await execute(client,model,root,limits,scenario,interaction)


async def execute(client,model,root,limits,scenario,interaction=None,*,trial=None):
    from .agents.adk import invoke
    budget = Budget(limits)
    partition = "practice" if trial is None else "scored"
    config = configuration_record(model,limits)
    if trial is not None and (interaction is not None or trial["configuration"]!=config
                              or trial["scenario"]!=scenario or limits!=Limits()):
        raise ValueError("trial configuration mismatch")
    history = History(root,budget)
    plan = inventory(scenario,partition)
    print("Trace",history.directory)
    history.write("manifest",dict(schema_version=2,run_id=history.id,mode=partition,
        trial=trial["slot"] if trial else None,inventory=plan,scenario_version=1,
        scenario_hash=sha256((SOURCE/"scenarios"/(scenario+".json")).read_bytes()).hexdigest(),
        interaction="collaborative" if interaction else "autonomous",scenario=scenario,
        planner=dict(automatic_index=scenario=="P1",statistics="fresh, no ANALYZE"),**config))
    def check(revision,key,payload,*args):
        if scenario=="P1":
            return verify(key,payload.index,*args,revision.constraints)
        return rewrites.verify_sql(scenario,revision.clarification,key,payload,*args)
    def tools(role,revision,budget,log,observations,development):
        return Tools(role,revision,budget,log,scenario,observations,development)
    return await run(history,lambda:load(scenario),
                     preflight if scenario=="P1" else lambda b:rewrites.preflight(scenario,b),
                     lambda view,scope:invoke(client,model,view,scope),
                     tools,check,plan,interaction,amend)


def show_summary(directory,result):
    proposals = {}
    causes = {}
    for path in sorted(directory.glob("0*.json")):
        event = json.loads(path.read_text(encoding="utf-8"))
        detail = event["details"]
        if event["kind"] == "diagnosis":
            print("Diagnosis",sanitized(detail["result"]))
        elif event["kind"] == "feedback":
            causes[detail["id"]] = [detail["kind"],detail["content"]]
        elif event["kind"] == "design_gap":
            causes[event["id"]] = [detail["result"]["gap"],detail["result"]["reason"]]
        elif event["kind"] == "verdict":
            causes[event["id"]] = [detail["result"]["decision"],detail["result"]["reasons"]]
        elif event["kind"] in ("evidence","derived_evidence"):
            causes[detail["id"]] = [detail["source"],detail["observation"][:160]]
        elif event["kind"] == "proposed":
            proposals[detail["id"]] = detail["payload"]
            label = "validated" if (detail["id"] == result.candidate_id and
                                     result.status=="VALIDATED") else "unvalidated"
            print("Candidate", detail["id"], label, sanitized(detail["payload"]))
        elif event["kind"] == "change":
            old,new = proposals[detail["prior"]],proposals[detail["candidate"]]
            before,after = (v.get("index") or v.get("query") for v in (old,new))
            print("Changed" if before!=after else "Unchanged proposal",
                  sanitized(before),"->",sanitized(after))
            print("Reason",sanitized(new["reason"]))
            for ref in detail["triggers"]+detail["evidence"]:
                print("Trigger",ref,sanitized(causes[ref]))
        elif event["kind"] in ("development","final"):
            print("Verification",detail["phase"],detail["binding"]["candidate"],
                  "semantics",detail["semantics"],"plan",detail["plan"],
                  "constraints",detail["constraints"],"timed",detail["timed"])
        elif (event["kind"] == "measurement" and detail["phase"] == "development"
              and detail["public"] and not detail.get("syntax_error")):
            print("Public fixture",detail["fixture"])
            for label,metric in zip(("baseline","candidate"),detail["baseline_candidate_ns"]):
                print(label,metric["plan"],"median_ns",metric["median_ns"])
    print(sanitized(result))


async def live(scenario, collaborative, limits):
    model,key = configuration()
    async with client_for(key) as client:
        result = await practice(client,model,ROOT/"runs",limits,scenario,
                                Interaction() if collaborative else None)
    show_summary(ROOT/"runs"/result.run_id,result)
    return 0 if result.status == "VALIDATED" else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["check-schemas","practice"])
    parser.add_argument("--scenario",choices=["P1","J1","A1"],default="P1")
    parser.add_argument("--collaborative",action="store_true")
    parser.add_argument("--wait",type=float,default=300)
    parser.add_argument("--provider-timeout",type=float,default=DEFAULT_TIMEOUT,
                        help="Maximum seconds per provider request, capped by remaining active time")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.environ["OTEL_SDK_DISABLED"] = "true"
    try:
        limits = Limits(human_seconds=args.wait,provider_seconds=args.provider_timeout)
        return asyncio.run(check_schemas(limits.provider_seconds) if args.command=="check-schemas" else
                           live(args.scenario,args.collaborative,limits))
    except Exception as exc:
        print("FAILED configuration or runtime", type(exc).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
