"""Offline deadlines with real ADK role sessions and no network traffic."""
import asyncio
import json
from types import SimpleNamespace
import httpx2
import pytest
from openai import APITimeoutError

from solutionloop.application.budget import Budget, Exhausted
from solutionloop.agents.adk import ResponsesModel
from solutionloop.agents.responses import client_for, timeout_kind
from solutionloop.cli import practice
from solutionloop.domain.records import Limits
from test_scenarios import Controlled


@pytest.mark.parametrize("value", [0,-1,float("inf"),301])
def test_timeout_config(value):
    with pytest.raises(ValueError):
        Limits(provider_seconds=value)


def test_j1_design_timeout_preserves_evidence(tmp_path,monkeypatch):
    from solutionloop.agents import adk
    closed = []
    close = adk.InMemoryRunner.close

    async def record_close(runner):
        await close(runner)
        closed.append(True)

    class SlowDesign(Controlled):
        async def create(self, **params):
            if len(self.requests)==2:
                self.requests.append("design")
                assert params["timeout"]==60
                raise APITimeoutError(request=httpx2.Request("POST","https://example.invalid")) from httpx2.ReadTimeout("PRIVATE")
            return await super().create(**params)

    monkeypatch.setattr(adk.InMemoryRunner,"close",record_close)
    provider = SlowDesign(None)
    result = asyncio.run(practice(provider,"offline",tmp_path,scenario="J1"))
    assert len(closed)==2
    assert result.status=="FAILED" and result.reason=="design.APITimeoutError"
    assert result.usage.models==len(provider.requests)==3 and result.usage.tools==1
    assert len(result.evidence)==1 and not result.checks and result.candidate_id is None
    directory=tmp_path/result.run_id
    events=[json.loads(p.read_text()) for p in sorted(directory.glob("0*.json"))]
    assert "PRIVATE" not in str(events)
    assert json.loads((directory/"manifest.json").read_text())["settings"]["timeout"]==60
    times=[e["details"] for e in events if e["kind"]=="request_timing"]
    assert len(times)==3 and times[-1]["stage"]=="design.structured_output"
    assert times[-1]["timeout_kind"]=="read" and times[-1]["elapsed_ms"]>=0


@pytest.mark.parametrize("active,operation,expected", [(5,.025,TimeoutError),(.025,5,Exhausted)])
@pytest.mark.parametrize("suppress",[False,True])
def test_cancellation_and_late_results(active,operation,expected,suppress):
    b=Budget(Limits(seconds=active,provider_seconds=operation))
    seen=[]
    events=[]
    async def create(**kwargs):
        seen.append(kwargs["timeout"])
        try:
            await asyncio.sleep(2)
        except asyncio.CancelledError:
            if suppress:
                return SimpleNamespace(status="completed")
            raise
        finally:
            seen.append("closed")
    adapter=ResponsesModel(model="offline",client=SimpleNamespace(responses=SimpleNamespace(create=create)),
        view=SimpleNamespace(role="design"),tools_scope=SimpleNamespace(budget=b,log=lambda k,d:events.append((k,d))))
    with pytest.raises(expected):
        asyncio.run(adapter.request())
    assert len(seen)==2 and 0<seen[0]<=min(active,operation) and seen[1]=="closed"
    assert b.counts["models"]==1 and adapter.answer is None
    timing=next(d for k,d in events if k=="request_timing")
    assert timing["timeout_kind"]==("active_deadline" if expected is Exhausted else "request_deadline")


def test_outer_deadline_without_provider(tmp_path,monkeypatch):
    from solutionloop.agents import adk
    from solutionloop import cli
    closed=[]
    async def stalled(*args):
        try:
            await asyncio.sleep(3)
        finally:
            closed.append(True)
    monkeypatch.setattr(adk,"invoke",stalled)
    monkeypatch.setattr(cli,"preflight",lambda budget:cli.load().checksum)
    result=asyncio.run(practice(None,"offline",tmp_path,Limits(seconds=.4)))
    assert result.status=="BUDGET_EXHAUSTED" and closed and result.usage.active_ms<2000


@pytest.mark.parametrize("kind",["Connect","Read","Write","Pool"])
def test_sdk_timeout_is_transport_only_and_never_retried(monkeypatch,kind):
    attempts=[]
    async def offline_send(self,request,**kwargs):
        attempts.append(request.extensions["timeout"])
        assert "timeout" not in json.loads(request.content)
        raise getattr(httpx2,kind+"Timeout")("PRIVATE",request=request)
    monkeypatch.setattr(httpx2.AsyncClient,"send",offline_send)
    async def exercise():
        async with client_for("offline-test-only") as sdk:
            assert sdk.max_retries==0
            with pytest.raises(APITimeoutError) as error:
                await sdk.responses.create(model="offline",input="test",store=False,timeout=1.5)
            assert timeout_kind(error.value)==kind.lower()
        assert sdk.is_closed()
    asyncio.run(exercise())
    assert len(attempts)==1
    assert all(attempts[0][name]==1.5 for name in ("connect","read","write","pool"))
