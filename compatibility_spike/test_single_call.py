"""Offline SDK serialization and classification checks. No provider traffic."""
import asyncio
import json

import httpx2
from openai import AsyncOpenAI

from compatibility_spike.single_call import CASES, FLAG, request, sample


def test_wire_and_denials():
    sent = []
    call = dict(type="function_call",name="schema",arguments="{}",call_id="one")
    outputs = [[call], [call], [], [call,dict(call,call_id="two")],
               [dict(call,arguments="private")], [dict(type="message",content=[])]]

    async def transport(req):
        sent.append(json.loads(req.content))
        if len(sent)>len(outputs):
            return httpx2.Response(400,json={"error":dict(param=FLAG,code="unsupported_parameter",
                                                           message="private")})
        return httpx2.Response(200,json=dict(status="completed",output=outputs[len(sent)-1]))

    async def run():
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(transport),trust_env=False)
        async with AsyncOpenAI(base_url="https://example.invalid/v1",api_key="offline",
                               http_client=http,max_retries=0) as client:
            return [await sample(client,request("offline",CASES[0],i>0),5) for i in range(7)]

    rows = asyncio.run(run())
    assert len(sent)==7 and FLAG not in sent[0] and sent[1]==sent[0]|{FLAG:False}
    assert [r["calls"] for r in rows]==[1,1,0,2,1,0,None]
    assert [r["category"] for r in rows]==[
        "valid_single","valid_single","empty_or_oversized_output","multiple_calls",
        "invalid_json","message_instead_of_call","request_error"]
    assert rows[-1]["http_status"]==400 and rows[-1]["param"]==FLAG
    assert "private" not in json.dumps(rows)
