"""Offline provider responses only. ADK, tools, controller and databases are real."""
import asyncio
import json
from types import SimpleNamespace as Obj
import pytest
from solutionloop.cli import practice
from solutionloop.domain.records import Limits


def assessment(check):
    return dict(semantics="comparison "+check["semantics"],
                plan="access "+check["plan"],constraints="limits "+check["constraints"],
                timing="measured" if check["timed"] else "no timing")


class OfflineProvider:
    def __init__(self, mode="normal"):
        self.mode = mode
        self.responses = self
        self.requests = []
        self.evidence = None

    async def create(self, **kw):
        self.requests.append(json.dumps(kw, default=vars))
        if self.mode == "bad_request":
            import httpx2
            from openai import BadRequestError
            request = httpx2.Request("POST", "https://example.invalid")
            raise BadRequestError("PRIVATE_VALUE", response=httpx2.Response(400, request=request),
                                  body={"code":"unsupported_value","param":"tool_choice",
                                        "message":"PRIVATE_VALUE"})
        if self.mode == "outage":
            raise RuntimeError("PRIVATE_VALUE")
        if "tools" in kw:
            names = [tool["name"] for tool in kw["tools"]]
            name = "verify" if "verify" in names else ("results" if self.mode=="rows" else "plan")
            if self.mode=="three_then_denied":
                if len(self.requests)==7:
                    return Obj(status="completed",output=[Obj(type="message",text="PRIVATE_VALUE")])
                name = {1:"plan",3:"schema",5:"indexes"}[len(self.requests)]
            if self.mode == "deny":
                name = "verify"
            if self.mode == "missing" and "verify" in names:
                name = "plan"
            args = "{}"
            if "preview" in names:
                name = "preview"
                args = json.dumps(dict(table="events",columns=["kind"]))
            return Obj(status="completed",output=[Obj(type="function_call",name=name,
                arguments=args,call_id="call"+str(len(self.requests)))])
        role = kw["text"]["format"]["name"]
        assert kw["text"]["format"]["strict"]
        if role != "design":
            item = kw["input"][-1]
            assert item["type"]=="function_call_output"
            assert item["call_id"]=="call"+str(len(self.requests)-1)
            evidence = json.loads(item["output"])
        if role=="diagnose":
            self.evidence = evidence["id"]
            result = dict(findings=[dict(claim="scan",
                uncertainty="distribution", evidence=["bad" if self.mode=="stale" else self.evidence])])
        elif role=="design":
            assert "Data: " in self.requests[-1]
            # Use current IDs after an explicit evidence rebind, as a model must.
            content = kw["input"][0]["content"].split("Data: ",1)[1]
            view = json.JSONDecoder().raw_decode(content)[0]
            current = next(o for o in view["observations"]
                           if o["id"]==view["diagnosis"]["findings"][0]["evidence"][0])
            self.evidence = current["id"]
            wrong = self.mode=="bad" or (self.mode=="revise" and len(self.requests)==3)
            result = dict(index=dict(table="events",columns=["kind" if wrong else "customer_id"]),
                effects="lookup",tradeoff="storage",alternative="wider",reason="access",
                evidence=[self.evidence])
        else:
            assert "preview" not in [t["name"] for t in json.loads(self.requests[-2])["tools"]]
            result = dict(decision="accept",checks={evidence["id"]:assessment(evidence)},reasons=["verified"],gaps=[])
            if self.mode=="invented":
                result["checks"]["PRIVATE_VALUE"] = assessment(evidence)
        raw = json.dumps(dict(kind="finish", result=result))
        if self.mode=="three_then_denied" or (self.mode=="preview" and role=="design" and len(self.requests)==3):
            raw = json.dumps(dict(kind="continue",result=None))
        if self.mode=="invalid":
            raw = "PRIVATE_VALUE"
        msg = Obj(type="message",role="assistant",content=[Obj(type="output_text",text=raw)])
        return Obj(status="completed",output=[msg],output_text=raw)


def run(tmp_path, mode, limits=Limits()):
    provider = OfflineProvider(mode)
    result = asyncio.run(practice(provider,"offline",tmp_path,limits))
    path = tmp_path / result.run_id
    assert json.loads((path/"result.json").read_text())["status"] == result.status
    trace = [json.loads(p.read_text()) for p in sorted(path.glob("0*.json"))]
    assert [e["sequence"] for e in trace] == list(range(1,len(trace)+1))
    assert "PRIVATE_VALUE" not in str(trace)
    return result, trace, provider


@pytest.mark.parametrize("mode", ["normal","rows"])
def test_full_trace(tmp_path,mode):
    result, trace, provider = run(tmp_path,mode,Limits(models=5,tools=2))
    assert result.status=="VALIDATED"
    assert result.usage.models == len(provider.requests) == 5
    assert result.usage.tools == 2
    assert len(result.checks)==2
    assert sum(e["kind"]=="freeze" for e in trace)==1
    assert ("SCAN events" if mode=="normal" else "refund") in provider.requests[2]
    assert all("practice" not in req and "scored" not in req for req in provider.requests)


@pytest.mark.parametrize("mode", ["outage","invalid","stale","deny","missing","bad"])
def test_fail_closed(tmp_path,mode):
    result,trace,provider = run(tmp_path,mode,Limits(revisions=0))
    assert result.status == ("BUDGET_EXHAUSTED" if mode=="bad" else "FAILED")
    assert result.usage.models == len(provider.requests)
    assert not any(e["kind"]=="freeze" for e in trace)


@pytest.mark.parametrize("mode,cost", [("preview",7),("revise",8)])
def test_optional_action_and_repair(tmp_path,mode,cost):
    result,trace,provider = run(tmp_path,mode)
    manifest = json.loads((tmp_path/result.run_id/"manifest.json").read_text())
    assert manifest["settings"]["parallel_tool_calls"] is False
    roles = []
    requests = [e for e in trace if e["kind"]=="model_request"]
    assert len(requests)==len(provider.requests)
    for event,raw in zip(requests,provider.requests,strict=True):
        body = json.loads(raw)
        if event["details"]["tool_selection"]:
            roles.append(event["stage"])
            assert body["tools"] and body["parallel_tool_calls"] is False
        else:
            from solutionloop.agents.schemas import contract, schema_for
            assert "parallel_tool_calls" not in body and "tools" not in body
            role = event["stage"]
            aliases = tuple(json.loads(item["output"])["id"] for item in body["input"]
                            if item.get("type")=="function_call_output") if role=="evaluate" else ()
            assert body["text"]==contract(role,schema_for(role,aliases=aliases))["text"]
    assert roles==["diagnose","design" if mode=="preview" else "evaluate","evaluate"]
    assert result.status=="VALIDATED"
    assert result.usage.models == cost
    assert result.usage.revisions == int(mode=="revise")
    assert result.usage.tools==3
    if mode=="revise":
        context=json.loads(provider.requests[5])["input"][0]["content"].split("Data: ",1)[1]
        critique=json.JSONDecoder().raw_decode(context)[0]["reassessment"]
        assert critique["decision"]=="accept" and critique["objective"]["plan"]=="fail"
        assert critique["required_action"]=="design"
        from solutionloop.cli import show_summary
        from contextlib import redirect_stdout
        from io import StringIO
        out=StringIO()
        with redirect_stdout(out):
            show_summary(tmp_path/result.run_id,result)
        assert all(word in out.getvalue() for word in ("Changed","Trigger","Reason","Verification"))
        proposals = [e["details"] for e in trace if e["kind"]=="proposed"]
        assert proposals[1]["prior"]==proposals[0]["id"]
        frozen = [e["details"]["candidate"] for e in trace if e["kind"]=="freeze"]
        assert frozen == [proposals[1]["id"]] == [result.candidate_id]
    else:
        assert "preview" in provider.requests[4]
        assert "preview" not in [t["name"] for t in json.loads(provider.requests[5])["tools"]]


@pytest.mark.parametrize("case",["valid","mixed","uncited","neither"])
def test_plan_then_empty_indexes(tmp_path,case):
    class TwoProbes(OfflineProvider):
        async def create(self,**params):
            reply=await super().create(**params)
            n=len(self.requests)
            if n==3:
                reply.output[0].name="indexes"
            if n not in (2,4,5):
                return reply
            packet=json.loads(reply.output_text)
            if n==2:
                self.plan=self.evidence
                packet=dict(kind="continue",result=None)
            elif n==4:
                assert json.loads(params["input"][-1]["output"])["observation"]==[]
                self.indexes=self.evidence
                packet["result"]["findings"][0].update(claim="scan without index",
                                                        evidence=[self.plan,self.evidence])
            else:
                result=packet["result"]
                result["evidence"]=[self.plan,self.indexes]
                if case=="mixed":
                    result["gap"]="unresolved ordering"
                elif case=="uncited":
                    result["evidence"]=[]
                elif case=="neither":
                    result.update(index=None,gap=None)
            reply.output_text=json.dumps(packet)
            reply.output[0].content[0].text=reply.output_text
            return reply
    provider=TwoProbes()
    result=asyncio.run(practice(provider,"offline",tmp_path))
    assert len(result.evidence)==2
    if case=="valid":
        assert result.status=="VALIDATED" and result.usage.models==7
    else:
        assert result.status=="FAILED" and result.reason=="design.ValidationError"
        assert result.usage.models==5 and not result.candidate_id and not result.checks


def test_request_limit(tmp_path):
    result,trace,provider = run(tmp_path,"normal",Limits(models=1))
    assert result.status=="BUDGET_EXHAUSTED"
    assert result.usage.models == len(provider.requests)==1


@pytest.mark.parametrize("plan,status",[("fail","REJECTED"),("unknown","INCONCLUSIVE")])
def test_sealed_rejection(tmp_path,monkeypatch,plan,status):
    from solutionloop import cli
    real = cli.verify
    def failed(*args):
        rows = real(*args)
        if args[2]=="final":
            rows[0] = rows[0].model_copy(update={"outcomes":("pass",plan,"pass")})
        return rows
    monkeypatch.setattr(cli,"verify",failed)
    result,trace,provider = run(tmp_path,"normal")
    assert result.status==status and len(provider.requests)==5


def test_offline_cli(tmp_path,monkeypatch,capsys):
    import sys
    from contextlib import asynccontextmanager
    from solutionloop import cli
    @asynccontextmanager
    async def offline_client(_):
        yield OfflineProvider()
    monkeypatch.setattr(cli,"configuration",lambda: ("offline",None))
    monkeypatch.setattr(cli,"client_for",offline_client)
    monkeypatch.setattr(cli,"ROOT",tmp_path)
    monkeypatch.setattr(sys,"argv",["solutionloop","practice"])
    assert cli.main()==0
    summary = capsys.readouterr().out
    assert all(s in summary for s in ("VALIDATED","customer_id","median_ns","SEARCH events"))


def test_excess_tools(tmp_path):
    result,trace,provider = run(tmp_path,"normal",Limits(tools=0))
    assert result.status == "BUDGET_EXHAUSTED" and result.usage.tools==0
    assert not any(e["kind"]=="evidence" for e in trace)


def test_diagnostic_request_matches_spike_and_reports_rejection(tmp_path):
    result, trace, provider = run(tmp_path,"bad_request")
    assert result.reason == "diagnose.BadRequestError" and result.status == "FAILED"
    assert result.usage.models == len(provider.requests) == 1 and result.usage.tools == 0
    request = json.loads(provider.requests[0])
    # SDK transport option, excluded from the Responses JSON body.
    assert request.pop("timeout")==60
    assert request.pop("parallel_tool_calls") is False
    assert set(request) == {"model","input","store","tools"} and request["store"] is False
    assert isinstance(request["input"][0]["content"],str)
    assert {t["name"] for t in request["tools"]} == {"schema","indexes","plan","results"}
    for tool in request["tools"]:
        assert tool["parameters"] == {"type":"object","properties":{},"additionalProperties":False}
    errors = [e["details"] for e in trace if e["kind"]=="provider_error"]
    assert errors == [dict(stage="diagnose.tool_selection",http_status=400,
                           code="unsupported_value",param="tool_choice")]


def test_three_observations_then_denial(tmp_path):
    # Reproduce the observed sequence. The particular denial is a test case,
    # since the historical trace did not record the shape of response seven.
    result, trace, provider = run(tmp_path,"three_then_denied")
    assert result.status=="FAILED" and result.usage.models==7 and result.usage.tools==4
    observations = [e["details"] for e in trace if e["kind"]=="evidence"]
    assert [o["source"] for o in observations]==["plan","schema","indexes"]
    assert result.evidence == tuple(o["id"] for o in observations)
    assert all(o["handle"] in provider.requests[2*i+1] and o["id"] not in provider.requests[2*i+1] for i,o in enumerate(observations))
    assert [e["details"]["kind"] for e in trace if e["kind"]=="decision"]==["continue"]*3
    denial = next(e["details"] for e in trace if e["kind"]=="denied")
    assert denial["category"]=="message_instead_of_call" and denial["origin"]=="model_output"
    assert denial["validator"]=="extract_call" and denial["stage"]=="diagnose.tool_selection"
    assert denial["path"]=="output" and denial["invariant"]
    assert not trace[-1]["details"]["validated"]


def test_failed_verdict_keeps_checks(tmp_path):
    result, trace, _ = run(tmp_path,"invented")
    assert result.status=="FAILED"
    assert result.checks == tuple(e["details"]["id"] for e in trace if e["kind"]=="development")
    assert len(result.checks)==1
    error = next(e["details"] for e in trace if e["kind"]=="validation_error")
    assert error["origin"]=="model_output" and error["path"]=="result.checks.other"
    assert error["category"]=="extra_forbidden"
    assert not any(e["kind"] in ("correction","verdict","freeze") for e in trace)


def test_resolved_checks_are_internal_ids(tmp_path):
    result,trace,provider = run(tmp_path,"normal")
    link = next(e["details"] for e in trace if e["kind"]=="check_reference")
    assert link["id"]==result.checks[0] and link["id"] not in provider.requests[-1]
    assert link["alias"] in provider.requests[-1]
    assert next(e["details"] for e in trace if e["kind"]=="verdict")["result"]["checks"]==[link["id"]]
