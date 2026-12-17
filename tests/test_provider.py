import pytest
from solutionloop.agents.adk import extract_call
from types import SimpleNamespace as Item


@pytest.mark.parametrize("output,category", [
    ([], "empty_or_oversized_output"),
    ([dict(type="function_call",name="plan",arguments="{",call_id="one")],"invalid_json"),
])
def test_production_selection_on_sdk_wire(tmp_path,output,category):
    import asyncio
    import json
    import httpx2
    from openai import AsyncOpenAI
    from solutionloop.cli import practice

    sent = []
    async def transport(request):
        sent.append(json.loads(request.content))
        return httpx2.Response(200,json=dict(status="completed",output=output))

    async def execute():
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(transport),trust_env=False)
        async with AsyncOpenAI(base_url="https://example.invalid/v1",api_key="offline",
                               http_client=http,max_retries=0) as client:
            return await practice(client,"offline",tmp_path)

    result = asyncio.run(execute())
    assert len(sent)==result.usage.models==result.usage.tools==1
    assert sent[0]["parallel_tool_calls"] is False and sent[0]["tools"]
    assert result.status=="FAILED" and result.reason=="diagnose.CheckError"
    assert not result.evidence and not result.checks and result.candidate_id is None
    events = [json.loads(p.read_text()) for p in (tmp_path/result.run_id).glob("0*.json")]
    assert [e["details"]["category"] for e in events if e["kind"]=="denied"]==[category]
    assert not any(e["kind"]=="tool_request" for e in events)

@pytest.mark.parametrize("args", ["[]",'{"sql":"bad"}','{"x":1,"x":1}'])
def test_untrusted_call(args):
    with pytest.raises(ValueError):
        extract_call(Item(status="completed",output=[Item(type="function_call",
            name="plan",arguments=args,call_id="a")]),{"plan"},set())


def test_duplicate_call():
    with pytest.raises(ValueError):
        extract_call(Item(status="completed",output=[Item(type="function_call",
            name="plan",arguments="{}",call_id="a")]),{"plan"},{"a"})


def test_provider_diagnostic_bounds():
    from solutionloop.agents.responses import provider_error
    err = Item(status_code=400,body={"error":{"code":"invalid_request_error",
               "param":"tools[2].parameters.required","message":"private"}})
    data = provider_error(err,"diagnose.tool_selection")
    assert data["code"] == "invalid_request_error"
    assert data["param"] == "tools[2].parameters.required"
    err.body = {"code":"private", "param":"tools[0].private"}
    assert "private" not in str(provider_error(err,"diagnose.tool_selection"))


def test_plain_text_cannot_replace_required_action():
    with pytest.raises(ValueError):
        extract_call(Item(status="completed",output=[Item(type="message")]),{"plan"},set())


@pytest.mark.parametrize("changes,category", [
    (dict(name="private"),"unauthorized_tool"),
    (dict(arguments="{"),"invalid_json"),
    (dict(arguments='{"secret":"private"}'),"unexpected_arguments"),
    (dict(call_id=None),"missing_call_id"),
    (dict(call_id="old"),"reused_call_id"),
    (dict(status="incomplete"),"incomplete_call"),
])
def test_selection_invariant(changes,category):
    from solutionloop.agents.responses import CheckError
    item = Item(**(dict(type="function_call",name="plan",arguments="{}",call_id="a")|changes))
    with pytest.raises(CheckError) as error:
        extract_call(Item(status="completed",output=[item]),{"plan"},{"old"})
    assert error.value.detail["category"]==category
    assert "private" not in str(error.value.detail)
