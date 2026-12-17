"""Scripted faults at the Responses boundary. Real ADK sessions and SQLite."""
import asyncio
import json
from types import SimpleNamespace as Obj

import pytest
from solutionloop.cli import practice
from solutionloop.domain.records import Limits
from test_scenarios import Controlled
from test_slice import OfflineProvider, assessment
from test_verifier import JOIN


def finish(result):
    raw=json.dumps(dict(kind="finish",result=result))
    return Obj(status="completed",output_text=raw,output=[Obj(type="message",role="assistant",
        content=[Obj(type="output_text",text=raw)])])


def batch(second="schema",args="{}"):
    return Obj(status="completed",output=[Obj(type="function_call",name=name,
        arguments=arguments,call_id=f"discarded{i}") for i,(name,arguments) in
        enumerate([("plan","{}"),(second,args)])])


def execute(tmp_path,provider,scenario="J1",limits=Limits()):
    result=asyncio.run(practice(provider,"offline",tmp_path,limits,scenario))
    events=[json.loads(p.read_text()) for p in sorted((tmp_path/result.run_id).glob("0*.json"))]
    return result,events


def details(events,kind):
    return [e["details"] for e in events if e["kind"]==kind]


class Fault(Controlled):
    def __init__(self,mode):
        super().__init__(JOIN)
        self.mode=mode

    async def create(self,**params):
        n=len(self.requests)+1
        if n==1 and self.mode in ("batch","repeat","global","mixed","args","reused"):
            self.requests.append(json.dumps(params))
            if self.mode=="mixed":
                return batch("verify")
            if self.mode=="args":
                return batch(args='{"x":1}')
            return batch()
        if n==2 and self.mode=="repeat":
            self.requests.append(json.dumps(params))
            return batch()
        if n==3 and self.mode in ("citation","twice"):
            self.requests.append(json.dumps(params,default=vars))
            assert "O1" in params["input"][-1]["content"]
            return finish(dict(findings=[dict(claim="reconsidered",uncertainty="limits",
                evidence=["O1" if self.mode=="citation" else "O2"])]))
        reply=await super().create(**params)
        if n==2 and self.mode=="reused":
            reply.output[0].call_id="discarded0"
        if n==2 and self.mode in ("citation","twice") or n==3 and self.mode=="global":
            return finish(dict(findings=[dict(claim="initial",uncertainty="limits",evidence=["O2"])]))
        return reply


@pytest.mark.parametrize("mode,tools",[("batch",3),("citation",2)])
def test_one_corrected_turn(tmp_path,mode,tools):
    provider=Fault(mode)
    result,events=execute(tmp_path,provider)
    assert result.status=="VALIDATED" and result.usage.revisions==1
    assert result.usage.models==len(provider.requests)==6 and result.usage.tools==tools
    assert result.usage.active_ms>0 and len(details(events,"request_timing"))==6
    assert len(details(events,"tool_request"))==len(details(events,"tool_received"))==2
    assert details(events,"tool_request")[0]["ordinal"]==1
    correction,=details(events,"correction")
    original=next(e for e in events if e["id"]==correction["original"])
    assert original["kind"] in ("denied","validation_error")
    assert original["details"]["category"]==correction["category"]
    outcome,=details(events,"correction_result")
    assert outcome["valid"] and outcome["original"]==correction["original"]
    assert details(events,"diagnosis")[0]["result"]["findings"][0]["evidence"]==list(result.evidence)
    assert all(result.evidence[0] not in req and result.candidate_id not in req for req in provider.requests)
    if mode=="citation":
        assert "reconsidered" in provider.requests[3]
    else:
        assert "Multiple calls rejected" in provider.requests[1] and "discarded0" not in provider.requests[1]


@pytest.mark.parametrize("mode,models,tools,used",[
    ("repeat",2,2,1),("reused",2,2,1),("mixed",1,1,0),("args",1,1,0),
    ("twice",3,1,1),("global",3,2,1)])
def test_no_second_attempt_or_unsafe_recovery(tmp_path,mode,models,tools,used):
    result,events=execute(tmp_path,Fault(mode))
    assert result.status=="FAILED" and result.usage.models==models and result.usage.tools==tools
    assert len(details(events,"correction"))==result.usage.revisions==used
    assert not result.checks and not result.candidate_id
    if mode in ("mixed","args","repeat","reused"):
        assert not details(events,"tool_request")
    if mode in ("repeat","reused","twice"):
        assert not details(events,"correction_result")[0]["valid"]


def test_global_across_agents(tmp_path):
    class TwoRoles(Fault):
        async def create(self,**params):
            reply=await super().create(**params)
            if len(self.requests)==4:
                return finish(dict(disposition="blocked",gap="unknown",reason="test",evidence=["O2"]))
            return reply
    result,events=execute(tmp_path,TwoRoles("citation"))
    assert result.reason=="design.CitationError" and result.status=="FAILED"
    assert result.usage.models==4 and len(details(events,"correction"))==1
    assert len(details(events,"citation_denied"))==2


def test_no_revision_capacity(tmp_path):
    result,events=execute(tmp_path,Fault("batch"),limits=Limits(revisions=0))
    assert result.status=="BUDGET_EXHAUSTED" and result.usage.models==1 and result.usage.tools==1
    assert details(events,"denied") and not details(events,"correction")


def test_challenge_and_new_diagnosis(tmp_path):
    class Challenge(Controlled):
        async def create(self,**params):
            reply=await super().create(**params)
            if len(self.requests)==2:
                return finish(dict(findings=[dict(claim="missing index",evidence=["O1"],uncertainty="high")]))
            if len(self.requests)==3:
                return finish(dict(disposition="investigate",gap="check join multiplicity",
                                   reason="index cannot change totals",evidence=["O1"]))
            if len(self.requests)==5:
                return finish(dict(findings=[dict(claim="fan out",evidence=["O2"],uncertainty="medium")]))
            return reply
    p=Challenge(JOIN)
    result,events=execute(tmp_path,p)
    assert result.status=="VALIDATED" and result.usage.revisions==1
    assert "check join multiplicity" in p.requests[3] and "missing index" in p.requests[3]
    assert "fan out" in p.requests[5] and len(details(events,"diagnosis"))==2
    assert [v["role"] for v in details(events,"handoff")]==[
        "diagnose","design","diagnose","design","evaluate"]


def test_preview_is_evidence_only(tmp_path):
    class Preview(OfflineProvider):
        async def create(self,**params):
            reply=await super().create(**params)
            if len(self.requests)==5:
                answer=json.loads(reply.output_text)["result"]
                answer["evidence"]=["O1","O2"]
                return finish(answer)
            return reply
    p=Preview("preview")
    result,events=execute(tmp_path,p,"P1")
    assert result.status=="VALIDATED"
    view,_=json.JSONDecoder().raw_decode(json.loads(p.requests[5])["input"][0]["content"].split("Data: ",1)[1])
    assert view["candidate"]["evidence"]==["O1","O2"]
    assert view["observations"][1]["provisional_input"]["columns"]==["kind"]
    assert details(events,"handoff")[-1]["observations"]==list(result.evidence)
    assert len(details(events,"development"))==len(details(events,"final"))==1


def test_evaluator_requests_redesign_even_on_pass(tmp_path):
    class Critique(Controlled):
        async def create(self,**params):
            reply=await super().create(**params)
            if len(self.requests)==5:
                answer=json.loads(reply.output_text)["result"]
                answer.update(decision="redesign",reasons=["discuss repeated child access"])
                return finish(answer)
            return reply
    p=Critique(JOIN)
    result,events=execute(tmp_path,p)
    assert result.status=="VALIDATED" and result.usage.revisions==1
    assert "discuss repeated child access" in p.requests[5]
    assert len(details(events,"development"))==2 and len(details(events,"diagnosis"))==1
    assert details(events,"superseded")[0]["candidate"]!=result.candidate_id


def test_second_verify_expands_slots_without_reassigning_assessments(tmp_path):
    class RepeatVerify(Controlled):
        async def create(self,**params):
            reply=await super().create(**params)
            if params.get("text",{}).get("format",{}).get("name")!="evaluate":
                return reply
            records=[json.loads(i["output"]) for i in params["input"]
                     if isinstance(i,dict) and i.get("type")=="function_call_output"]
            if len(records)==1:
                reply.output_text=json.dumps(dict(kind="continue",result=None))
                reply.output[0].content[0].text=reply.output_text
                return reply
            answer=json.loads(reply.output_text)["result"]
            answer["checks"]={r["id"]:dict(assessment(r),timing=label)
                              for r,label in zip(reversed(records),("second","first"),strict=True)}
            return finish(answer)

    p=RepeatVerify(JOIN)
    result,events=execute(tmp_path,p)
    assert result.status=="VALIDATED" and result.usage.models==7 and result.usage.tools==3
    schemas=[json.loads(p.requests[i])["text"]["format"]["schema"] for i in (4,6)]
    assert [s["$defs"]["Checks"]["required"] for s in schemas]==[["V1C1"],["V1C1","V1C2"]]
    verdict,=details(events,"verdict")
    assert [(a["ref"],a["timing"]) for a in verdict["assessments"]]==[
        ("V1C1","first"),("V1C2","second")]
    assert verdict["result"]["checks"]==[r["id"] for r in details(events,"development")]
    assert len(set(verdict["result"]["checks"]))==2 and not details(events,"correction")


def test_partial_final_cannot_validate(tmp_path,monkeypatch):
    from solutionloop.sqlite_lab import rewrites
    verify=rewrites.verify_sql
    def incomplete(*args):
        rows=verify(*args)
        return rows[:-1] if args[4]=="final" else rows
    monkeypatch.setattr(rewrites,"verify_sql",incomplete)
    result,events=execute(tmp_path,Controlled(JOIN))
    assert result.status=="FAILED" and details(events,"freeze") and not details(events,"final")
    assert details(events,"validation_error")[-1]["category"]=="invalid_inventory"
    assert not details(events,"correction")


def test_no_correction_with_empty_request_or_tool_budget(tmp_path):
    for limit in (Limits(models=1),Limits(tools=1)):
        result,events=execute(tmp_path,Fault("batch"),limits=limit)
        assert result.status=="BUDGET_EXHAUSTED" and result.usage.models==result.usage.tools==1
        assert not details(events,"correction") and result.usage.revisions==0
