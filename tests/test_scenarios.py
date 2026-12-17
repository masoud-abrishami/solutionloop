"""Controlled provider inputs with real ADK role sessions, workers and verifier."""
import asyncio
import pytest
import json
from types import SimpleNamespace as Obj
from solutionloop.cli import practice
from test_verifier import JOIN, MEMBER
from test_slice import assessment


class Controlled:
    investigate = False

    def __init__(self,sql):
        self.responses = self
        self.sql = sql
        self.requests = []
        self.evidence = None

    async def create(self,**params):
        self.requests.append(json.dumps(params,default=vars))
        if "tools" in params:
            name = "verify" if any(t["name"]=="verify" for t in params["tools"]) else "results"
            if self.investigate and len(self.requests)==1:
                name = "plan"
            return Obj(status="completed",output=[Obj(type="function_call",name=name,
                        arguments="{}",call_id="local"+str(len(self.requests)))])
        schema = params["text"]["format"]
        role = schema["name"]
        if role=="diagnose":
            self.evidence = json.loads(params["input"][-1]["output"])["id"]
            answer = dict(findings=[dict(claim="observed",uncertainty="limits",
                                                              evidence=[self.evidence])])
            if self.investigate and len(self.requests)==2:
                answer = dict(gap="Does membership remain active on its expiration day?",
                              reason="A scan shows execution, not whether day 100 is inclusive.",
                              evidence=[self.evidence])
                if self.investigate=="mixed":
                    answer.update(findings=[],supported=True)
                if self.investigate=="missing":
                    del answer["reason"]
                if self.investigate=="unknown":
                    answer["evidence"]=["PRIVATE_VALUE"]
        elif role=="design":
            assert "Rewrite" in schema["schema"]["$defs"]
            answer = dict(query=self.sql,reason="repair",alternative="alternative",effects="correct",
                          tradeoff="cost",evidence=[self.evidence])
        else:
            check = json.loads(params["input"][-1]["output"])
            assert set(check)=={"id","semantics","plan","constraints","timed"}
            answer = dict(decision="accept",checks={check["id"]:assessment(check)},reasons=["checked"],gaps=[])
        raw = json.dumps(dict(kind="finish",result=answer))
        return Obj(status="completed",output_text=raw,output=[Obj(type="message",role="assistant",
                    content=[Obj(type="output_text",text=raw)])])


def test_ambiguous_even_if_model_guesses(tmp_path):
    class Guess(Controlled):
        async def create(self,**params):
            reply=await super().create(**params)
            if len(self.requests)==2:
                packet=json.loads(reply.output_text)
                packet["result"]["findings"][0]["claim"]="The baseline proves end day is inclusive"
                reply.output_text=json.dumps(packet)
                reply.output[0].content[0].text=reply.output_text
            return reply
    p = Guess(MEMBER.format(">="))
    result = asyncio.run(practice(p,"offline",tmp_path,scenario="A1"))
    events=[json.loads(path.read_text()) for path in (tmp_path/result.run_id).glob("0*.json")]
    blocker,=[e["details"] for e in events if e["kind"]=="blocker"]
    assert blocker["unresolved_requirements"] and not blocker["model_gap"]
    assert result.status=="INSUFFICIENT_EVIDENCE" and result.gaps and result.evidence
    assert len(p.requests)==2 and not result.checks and result.candidate_id is None


@pytest.mark.parametrize("mode",["gap","mixed","missing","unknown"])
def test_boundary_probe(tmp_path,mode):
    p = Controlled(MEMBER.format(">="))
    p.investigate = mode
    result = asyncio.run(practice(p,"offline",tmp_path,scenario="A1"))
    assert len(p.requests)==2 and "SCAN memberships" in p.requests[-1]
    assert not result.checks and result.candidate_id is None
    events = [json.loads(f.read_text()) for f in (tmp_path/result.run_id).glob("0*.json")]
    assert "PRIVATE_VALUE" not in str(events)
    if mode=="gap":
        assert result.status=="INSUFFICIENT_EVIDENCE" and "expiration" in result.gaps[0]
        diagnosis=next(e["details"]["result"] for e in events if e["kind"]=="diagnosis")
        assert diagnosis["evidence"]==list(result.evidence) and p.evidence=="O1" and diagnosis["reason"]
    else:
        assert result.status=="FAILED" and not result.gaps
        error=next(e["details"] for e in events if e["kind"]=="validation_error")
        assert error["category"]==dict(missing="missing",mixed="extra_forbidden",
                                       unknown="unknown_reference")[mode]
        if mode=="missing":
            assert error["path"]=="result.reason"


@pytest.mark.parametrize("scenario",["P1","J1","A1"])
def test_multiple_diagnostic_calls_denied_before_dispatch(tmp_path,scenario):
    class Multiple(Controlled):
        async def create(self,**params):
            self.requests.append(params)
            # An unsafe pair with a reused ID must never be corrected.
            return Obj(status="completed",output=[Obj(type="reasoning"),
                Obj(type="function_call",name="schema",arguments="{}",call_id="one"),
                Obj(type="function_call",name="plan",arguments="{}",call_id="one")])
    provider=Multiple(None)
    result=asyncio.run(practice(provider,"offline",tmp_path,scenario=scenario))
    assert result.status=="FAILED" and result.reason=="diagnose.CheckError"
    assert len(provider.requests)==result.usage.models==result.usage.tools==1
    assert provider.requests[0]["parallel_tool_calls"] is False
    assert not (result.evidence or result.checks or result.candidate_id or result.gaps)
    events=[json.loads(f.read_text()) for f in sorted((tmp_path/result.run_id).glob("0*.json"))]
    assert [e["kind"] for e in events]==["revision","handoff","model_request","request_timing","denied","terminal"]
    denial=events[4]["details"]
    assert denial["stage"]=="diagnose.tool_selection" and denial["validator"]=="extract_call"
    assert denial["category"]=="multiple_calls" and denial["path"]=="output"


def test_join_workflow(tmp_path):
    class SchemaFirst(Controlled):
        async def create(self, **params):
            reply = await super().create(**params)
            if len(self.requests)==4:
                # Reproduce J1's preference whenever the first menu permits it.
                if any(t["name"]=="schema" for t in params["tools"]):
                    reply.output[0].name = "schema"
            return reply
    p = SchemaFirst(JOIN)
    result = asyncio.run(practice(p,"offline",tmp_path,scenario="J1"))
    assert result.status=="VALIDATED" and len(result.checks)==2
    assert [t["name"] for t in json.loads(p.requests[3])["tools"]]==["verify"]
    assert len(p.requests)==5
    events=[json.loads(f.read_text()) for f in (tmp_path/result.run_id).glob("0*.json")]
    assert len(next(e["details"]["cases"] for e in events if e["kind"]=="development"))==3
    review=next(e["details"] for e in events if e["kind"]=="reference_review")
    assert review["expected"]==review["received"]==["V1C1"]
    assert "coalesce" not in p.requests[2]
    assert "select sum(l.cents)" not in p.requests[2].lower()
    assert all("scored" not in s and "practice" not in s for s in p.requests)


def test_unsafe_proposal_never_validates(tmp_path):
    p = Controlled("DELETE FROM orders")
    result = asyncio.run(practice(p,"offline",tmp_path,scenario="J1"))
    assert result.status=="FAILED" and not result.checks
