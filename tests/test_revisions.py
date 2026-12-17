"""Scripted feedback tests. These cannot count as a genuine demonstration."""
import asyncio
import json
import pytest
from solutionloop.cli import practice
from solutionloop.console import Interaction
from solutionloop.domain.records import Limits
from test_slice import OfflineProvider
from test_scenarios import Controlled
from test_verifier import MEMBER


def collaborative(tmp_path,provider,inputs,scenario="P1",limits=Limits()):
    prompts = []
    def respond(seconds):
        prompts.append(seconds)
        return next(inputs)
    ui=Interaction(respond)
    result=asyncio.run(practice(provider,"offline",tmp_path,limits,scenario=scenario,interaction=ui))
    events=[json.loads(p.read_text()) for p in sorted((tmp_path/result.run_id).glob("0*.json"))]
    return result,events,prompts


@pytest.mark.parametrize("rule,op",[("inclusive",">="),("exclusive",">")])
def test_clarify(tmp_path,rule,op):
    p=Controlled(MEMBER.format(op))
    p.investigate=True
    result,events,prompts=collaborative(tmp_path,p,iter(["clarify "+rule,"",""]),"A1")
    assert result.status=="VALIDATED" and result.usage.revisions==1
    assert len(prompts)==3 and result.usage.models==7
    assert rule in p.requests[2]
    assert len([e for e in events if e["kind"]=="revision"])==2


@pytest.mark.parametrize("kind",["evidence","correct"])
def test_restart(tmp_path,kind):
    p=OfflineProvider()
    result,events,_=collaborative(tmp_path,p,iter([kind+" public observation","",""]))
    assert result.status=="VALIDATED" and result.usage.revisions==1
    assert "public observation" in p.requests[2]
    assert result.evidence[0] not in p.requests[3]
    for i, role in [(2, "diagnose"), (4, "design")]:
        prompt = json.loads(p.requests[i])["input"][0]["content"]
        view, _ = json.JSONDecoder().raw_decode(prompt.split("Data: ", 1)[1])
        assert view["reassessment"]["required_action"] == role
        assert ("operator_action" in view["reassessment"]) == (role == "diagnose")


class Adjustable(OfflineProvider):
    async def create(self,**params):
        response = await super().create(**params)
        if params.get("text",{}).get("format",{}).get("name")=="design":
            context=params["input"][0]["content"]
            if "include-timestamp" in context:
                packet=json.loads(response.output_text)
                packet["result"]["index"]["columns"].append("occurred_at")
                response.output_text=json.dumps(packet)
                response.output[0].content[0].text=response.output_text
        return response


def test_new_design_and_fresh_pass(tmp_path,capsys):
    p=Adjustable()
    result,events,prompts=collaborative(tmp_path,p,iter(["","constraint include-timestamp",""]))
    assert result.status=="VALIDATED" and len(prompts)==3 and result.usage.revisions==1
    assert [e["details"]["expected"] for e in events if e["kind"]=="reference_review"]==[
        ["V1C1"],["V2C1"]]
    proposals=[e["details"] for e in events if e["kind"]=="proposed"]
    assert proposals[1]["prior"]==proposals[0]["id"]
    assert proposals[1]["revision"]!=proposals[0]["revision"]
    assert len(result.checks)==3
    assert [e["details"]["candidate"] for e in events if e["kind"]=="freeze"]==[proposals[1]["id"]]
    feedback=[e["details"] for e in events if e["kind"]=="feedback"]
    assert len(feedback)==3 and feedback[1]["author"]=="scripted"
    change,=[e["details"] for e in events if e["kind"]=="change"]
    assert feedback[1]["id"] in change["triggers"]
    derived,=[e["details"] for e in events if e["kind"]=="derived_evidence"]
    assert derived["derived_from"]==result.evidence[0] and derived["id"]==result.evidence[1]
    assert derived["handle"]=="O2" and proposals[1]["payload"]["evidence"]==[derived["id"]]
    out=capsys.readouterr().out
    assert all(t in out for t in ("include-timestamp","Changed","Reason","Trigger","Verification"))


def test_cannot_waive_constraints(tmp_path):
    result,events,_=collaborative(tmp_path,OfflineProvider(),iter(["","constraint include-timestamp",""]),
                                  limits=Limits(revisions=1))
    assert result.status=="BUDGET_EXHAUSTED"
    assert not any(e["kind"]=="freeze" for e in events)


def test_feedback_replaces_pending_actions_in_agent_views(tmp_path):
    class UnchangedDesign(OfflineProvider):
        async def create(self, **params):
            reply = await super().create(**params)
            role = params.get("text", {}).get("format", {}).get("name")
            if role == "design":
                packet = json.loads(reply.output_text)
                packet["result"]["index"]["columns"].append("occurred_at")
            elif role == "evaluate" and json.loads(params["input"][-1]["output"])["constraints"] == "fail":
                packet = json.loads(reply.output_text)
                packet["result"].update(decision="insufficient", gaps=["ordering requirement"])
            elif len(self.requests) == 9:
                reply.output[0].arguments = '{"extra":true}'
                return reply
            else:
                return reply
            reply.output_text = reply.output[0].content[0].text = json.dumps(packet)
            return reply

    provider = UnchangedDesign()
    result, events, _ = collaborative(tmp_path, provider, iter([
        "", "constraint single-column", "correct Temporary sorting is permitted."]))
    assert result.reason == "diagnose.CheckError" and result.usage.revisions == 2
    assert [e["details"]["constraints"] for e in events if e["kind"] == "development"] == ["pass", "fail"]
    assert [e["details"]["category"] for e in events if e["kind"] == "denied"] == ["unexpected_arguments"]
    assert not any(e["kind"] in ("freeze", "correction", "final") for e in events)
    for number, role, decision in [(6, "design", "accept"), (9, "diagnose", "insufficient")]:
        prompt = json.loads(provider.requests[number-1])["input"][0]["content"]
        view, _ = json.JSONDecoder().raw_decode(prompt.split("Data: ", 1)[1])
        assert view["problem"]["constraints"] == ["single-column"]
        review = view["reassessment"]
        assert review["required_action"] == view["role"] == role
        assert review["decision"] == decision and review["historical_verdict"] is True
        if role == "diagnose":
            assert review["gaps"] == ["ordering requirement"] and not view["observations"]


def test_merge_and_final_budget(tmp_path):
    result,events,prompts=collaborative(tmp_path,OfflineProvider("revise"),
        iter(["","constraint single-column",""]),limits=Limits(revisions=1))
    assert result.status=="VALIDATED" and result.usage.revisions==1
    assert len(prompts)==3


def test_unsupported_semantics(tmp_path):
    result,_,prompts=collaborative(tmp_path,OfflineProvider(),iter(["clarify arbitrary interpretation"]))
    assert result.status=="INSUFFICIENT_EVIDENCE" and len(prompts)==1


def test_no_prompt_after_exhaustion(tmp_path):
    result,_,prompts=collaborative(tmp_path,OfflineProvider("bad"),iter([""]),limits=Limits(revisions=0))
    assert result.status=="BUDGET_EXHAUSTED" and len(prompts)==1


def test_stale_evidence_is_not_authorized_after_rebinding(tmp_path):
    class Stale(OfflineProvider):
        async def create(self,**params):
            old = self.evidence
            response = await super().create(**params)
            if len(self.requests)==6:
                body=json.loads(response.output_text)
                assert body["result"]["evidence"]!=[old]
                body["result"]["evidence"]=[old]
                response.output_text=json.dumps(body)
                response.output[0].content[0].text=response.output_text
            return response
    result,events,_=collaborative(tmp_path,Stale(),iter(["","constraint single-column"]))
    assert result.status=="FAILED" and len(result.checks)==1
    assert not any(e["kind"]=="freeze" for e in events)


def test_rediagnose_before_replacement(tmp_path):
    class Challenge(OfflineProvider):
        async def create(self,**params):
            response = await super().create(**params)
            if len(self.requests)==5:
                packet=json.loads(response.output_text)
                packet["result"]["decision"]="rediagnose"
                response.output_text=json.dumps(packet)
                response.output[0].content[0].text=response.output_text
            return response
    provider=Challenge()
    result=asyncio.run(practice(provider,"offline",tmp_path))
    assert result.status=="VALIDATED" and result.usage.revisions==1 and len(result.checks)==3
    assert len(result.evidence)==2 and result.evidence[0]!=result.evidence[1]
    assert all(s in provider.requests[5] for s in ("previous_claims","rediagnose","SCAN events"))


def test_pending_design_gap_checkpoint(tmp_path):
    class Gap(OfflineProvider):
        async def create(self,**params):
            response=await super().create(**params)
            if len(self.requests)==3:
                packet=json.loads(response.output_text)
                packet["result"]=dict(disposition="blocked",gap="missing constraint",reason="index width unspecified",
                                      evidence=packet["result"]["evidence"])
                response.output_text=json.dumps(packet)
                response.output[0].content[0].text=response.output_text
            return response
    result,_,prompts=collaborative(tmp_path,Gap(),iter(["","constraint single-column",""]))
    assert result.status=="VALIDATED" and result.usage.revisions==1 and len(prompts)==3
