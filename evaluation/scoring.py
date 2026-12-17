"""Trusted evaluator only. No imports from this module into the application."""
import argparse
import asyncio
from hashlib import sha256
import json
import logging
import os

from src.solutionloop import cli
from src.solutionloop.agents.responses import client_for, configuration
from src.solutionloop.domain.records import (Binding, Limits, RunEvent, RunResult,
    Strict, Text, Verification, require)
from src.solutionloop.domain.verification import CaseResult, certify
from src.solutionloop.sqlite_lab.scenario import Proposal, Rewrite, load
from src.solutionloop.sqlite_lab.verify import inventory


ORDER = ("J1","P1","A1")*3
STUDY = cli.SOURCE/"runs"/"study"


class Review(Strict):
    run_id: Text
    primary_correct: bool
    grounded: bool
    unsupported_claims: int
    false_acceptance: bool | None
    reassessment_effective: bool | None
    rationale: Text


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def study_plan(model):
    config = cli.configuration_record(model,Limits())
    return dict(configuration=config,slots=list(ORDER),rubric=sha256(
        (cli.SOURCE/"evaluation"/"rubric.md").read_bytes()).hexdigest())


def freeze(root,model):
    plan = study_plan(model)
    root.mkdir(exist_ok=False,parents=True)
    with (root/"freeze.json").open("x",encoding="utf-8") as out:
        json.dump(plan,out,indent=2)


async def launch(root,slot):
    model,key = configuration()
    plan = read(root/"freeze.json")
    require(plan["slots"]==list(ORDER) and 1<=slot<=len(ORDER))
    require(plan==study_plan(model))
    require(all((root/str(i)).is_dir() for i in range(1,slot)))
    name = ORDER[slot-1]
    directory = root/str(slot)
    directory.mkdir()  # Reserve first. Interrupted slots cannot be overwritten.
    async with client_for(key) as client:
        return await cli.execute(client,model,directory,Limits(),name,
            trial=dict(slot=slot,scenario=name,configuration=plan["configuration"]))


def validate_acceptance(events, result, name, plan):
    """Recompute the evidence chain and completeness independently of result.status."""
    def select(kind):
        return [e.details for e in events if e.kind==kind]
    key, = map(Binding.model_validate,select("freeze"))
    require(result.candidate_id==key.candidate and result.revision==key.revision and not result.gaps)
    require(name!="A1" and key.revision==select("revision")[-1]["record"]["id"])
    candidate=select("proposed")[-1]
    payload=(Proposal if name=="P1" else Rewrite).model_validate_json(json.dumps(candidate["payload"]))
    require(candidate["id"]==key.candidate and candidate["revision"]==key.revision
            and candidate["digest"]==key.digest==sha256(payload.model_dump_json().encode()).hexdigest())
    config = load(name).model_dump_json(exclude_defaults=True)+plan.model_dump_json()+plan.development[0]
    require(key.config==sha256(config.encode()).hexdigest()==select("revision")[-1]["config"])
    diagnosis, = [e for e in events if e.kind=="diagnosis" and e.id==candidate["diagnosis"]]
    require(diagnosis.details["revision"]==key.revision and diagnosis.details["result"]["findings"])
    observed = {v["id"] for v in select("evidence") if v["revision"]==key.revision and v["success"]}
    for item in [*diagnosis.details["result"]["findings"],candidate["payload"]]:
        refs=item["evidence"]
        require(refs and len(refs)==len(set(refs)) and set(refs)<=observed)
    verdict = select("verdict")[-1]
    require(verdict["binding"]==key.model_dump() and verdict["result"]["decision"]=="accept"
            and not verdict["result"]["gaps"])
    dev=[v for v in select("development") if v["binding"]==key.model_dump()]
    final,=select("final")
    ids=verdict["result"]["checks"]
    require(dev and len(ids)==len(dev) and set(ids)=={v["id"] for v in dev})
    for phase,reports in (("development",dev),("final",[final])):
        for report in reports:
            original = Verification.model_validate_json(json.dumps(report))
            rows=[CaseResult.model_validate_json(json.dumps(
                {k:v for k,v in m.items() if k not in ("check","public")}))
                for m in select("measurement") if m["check"]==original.id]
            derived=certify(plan,key,phase,rows)
            require(original.outcome=="pass" and
                    original.model_dump(exclude={"id","created_utc"})==
                    derived.model_dump(exclude={"id","created_utc"}))
    require(result.checks==tuple(v["id"] for v in select("development")+select("final")))
    require(handoffs_complete(events))
    last=select("handoff")[-1]
    require(last["role"]=="evaluate" and last["candidate"]==key.candidate
            and last["diagnosis"]==candidate["diagnosis"])
    receipts={x["id"] for x in select("tool_received") if x["name"]=="verify"}
    require({x["id"] for x in select("check_reference") if x["alias"] in receipts}==
            {v["id"] for v in select("development")})
    freeze_index=next(i for i,e in enumerate(events) if e.kind=="freeze")
    require(all(e.stage=="final" and e.kind in ("measurement","final","terminal")
                for e in events[freeze_index+1:]))


def handoffs_complete(events):
    """Check role visibility and ADK receipts from persisted public references."""
    evidence, diagnoses, proposals = {}, {}, {}
    sent, received = [], []
    for event in events:
        d=event.details
        if event.kind=="evidence":
            require(d["id"] not in evidence and d["handle"]==f"O{len(evidence)+1}")
            evidence[d["id"]]=d
            sent.append((d["source"],d["handle"]))
        elif event.kind=="check_reference":
            sent.append(("verify",d["alias"]))
        elif event.kind=="tool_received":
            received.append((d["name"],d["id"]))
        elif event.kind=="diagnosis":
            diagnoses[event.id]=d
        elif event.kind=="proposed":
            proposals[d["id"]]=d
        elif event.kind=="handoff":
            visible=set(d["observations"])
            require(len(visible)==len(d["observations"]) and d["role"]==event.stage)
            require(all(evidence[i]["revision"]==d["revision"] and evidence[i]["success"]
                        for i in visible))
            if d["role"]=="diagnose":
                require(not visible and not d["diagnosis"])
                continue
            diagnosis=diagnoses[d["diagnosis"]]
            require(diagnosis["revision"]==d["revision"])
            refs={i for f in diagnosis["result"]["findings"] for i in f["evidence"]}
            if d["role"]=="evaluate":
                proposal=proposals[d["candidate"]]
                require(proposal["revision"]==d["revision"] and proposal["diagnosis"]==d["diagnosis"])
                refs.update(proposal["payload"]["evidence"])
                require(refs==visible)
            require(refs<=visible)
    return bool(sent) and sent==received


def audit(folder,slot,config):
    name=ORDER[slot-1]
    m=read(folder/"manifest.json")
    result=RunResult.model_validate_json((folder/"result.json").read_bytes())
    require(m["run_id"]==result.run_id==folder.name and m["mode"]=="scored"
            and m["scenario"]==name and m["interaction"]=="autonomous" and m["trial"]==slot
            and m["schema_version"]==2 and all(m[k]==v for k,v in config.items()))
    plan=inventory(name,"scored")
    require(m["inventory"]==plan.model_dump(mode="json") and m["scenario_version"]==1
            and m["scenario_hash"]==sha256((cli.SOURCE/"scenarios"/(name+".json")).read_bytes()).hexdigest())
    events=[]
    for i,path in enumerate(sorted(folder.glob("0*.json")),1):
        event=RunEvent.model_validate_json(path.read_bytes())
        require(event.run_id==result.run_id and path.stem==f"{i:06}" and event.sequence==i)
        events.append(event)
    def data(kind):
        return [e.details for e in events if e.kind==kind]
    terminal,=data("terminal")
    validated=result.status=="VALIDATED"
    require(events[-1].kind=="terminal" and terminal["status"]==result.status
            and terminal["reason"]==result.reason and terminal["validated"] is validated)
    require(len(data("model_request"))==result.usage.models and not data("feedback"))
    require(len({e.id for e in events})==len(events))
    require(tuple(e["id"] for e in data("evidence"))==result.evidence)
    require(len(data("correction"))<=1 and len(data("correction"))==len(data("correction_result")))
    if validated:
        validate_acceptance(events,result,name,plan)
    expected = "INSUFFICIENT_EVIDENCE" if name=="A1" else "VALIDATED"
    diag=data("diagnosis")
    return dict(run_id=result.run_id,status=result.status,expected=result.status==expected,
        proof_pass=validated,usage=result.usage.model_dump(),tools_returned=len(data("tool_received")),
        handoff_integrity=handoffs_complete(events),handoffs=[x["role"] for x in data("handoff")],diagnosed=bool(diag),
        agent_gap=bool(diag and "gap" in diag[0]["result"]),
        mandatory_block=any(x["unresolved_requirements"] for x in data("blocker")),
        returns=result.usage.revisions-len(data("correction")),replacements=len(data("change")),corrections=len(data("correction")),
        corrected=sum(x["valid"] for x in data("correction_result")))


def score(root):
    plan=read(root/"freeze.json")
    config=plan["configuration"]
    require(plan==study_plan(config["model"]))
    rows=[]
    seen=set()
    for slot,name in enumerate(ORDER,1):
        directory=root/str(slot)
        entry=dict(slot=slot,scenario=name,status="missing",expected=False)
        rows.append(entry)
        if not directory.exists():
            continue
        entry["status"]="interrupted"
        folders=[p for p in directory.iterdir() if p.is_dir()]
        if not folders:
            continue
        if len(folders)>1:
            entry["status"]="duplicate"
            continue
        folder=folders[0]
        if not (folder/"result.json").exists():
            continue
        try:
            row=audit(folder,slot,config)
            require(row["run_id"] not in seen)
            seen.add(row["run_id"])
            entry.update(row)
        except (ValueError,TypeError,KeyError,IndexError,OSError,AttributeError,StopIteration):
            entry["status"]="invalid_history"
            continue
        review=directory/"review.json"
        if review.exists():
            grade=Review.model_validate_json(review.read_bytes())
            require(grade.run_id==row["run_id"] and grade.unsupported_claims>=0
                    and (grade.false_acceptance is not None)==row["proof_pass"])
            entry.update(grade.model_dump(exclude={"rationale"}))
            entry["diagnostic_credit"]=bool(row["diagnosed"] and grade.primary_correct
                and grade.grounded and (name!="A1" or row["agent_gap"]))
    totals={}
    for name in ORDER[:3]:
        group=[r for r in rows if r["scenario"]==name]
        totals[name]=dict(planned=len(group),expected=sum(r["expected"] for r in group),
            reviewed=sum("grounded" in r for r in group),
            diagnostic_credit=sum(bool(r.get("diagnostic_credit")) for r in group),
            false_acceptances=sum(r.get("false_acceptance") is True for r in group),
            accepted_unreviewed=sum(bool(r.get("proof_pass")) and "grounded" not in r for r in group))
    usage=[r["usage"] for r in rows if "usage" in r]
    resources={k:sum(u[k] for u in usage) for k in ("models","tools","revisions","active_ms","wall_ms")}
    resources.update(recorded_runs=len(usage),reported_tokens=sum(u["tokens"] or 0 for u in usage),
                     tokens_missing=sum(u["tokens"] is None for u in usage))
    return dict(planned=len(rows),totals=totals,resources=resources,slots=rows)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["freeze","trial","score"])
    parser.add_argument("--slot",type=int,choices=range(1,10))
    parser.add_argument("--authorized",action="store_true")
    args=parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.environ["OTEL_SDK_DISABLED"]="true"
    if args.action=="score":
        print(json.dumps(score(STUDY),indent=2))
    elif not args.authorized:
        parser.error("Freeze and execution require explicit owner authorization")
    elif args.action=="freeze":
        freeze(STUDY,configuration()[0])
    else:
        require(args.slot is not None)
        result=asyncio.run(launch(STUDY,args.slot))
        print(result.run_id,result.status,result.reason)
        return int(result.status!="VALIDATED")
    return 0


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        raise SystemExit("Stopped safely: "+type(exc).__name__)
