"""Local SDK transport and strict response checks. No university connection."""
import asyncio
import json
from types import SimpleNamespace

import httpx2
import pytest
from jsonschema import Draft202012Validator
from openai import AsyncOpenAI
from pydantic import ValidationError

from compatibility_spike import assessment_slots as probe
from src.solutionloop.agents.schemas import contract, schema_for
from src.solutionloop.domain.records import Assessment


def answer(*aliases, decision="redesign"):
    checks = {a: dict(semantics="interpret "+a, plan="plan", constraints="limits",
                      timing="availability only") for a in aliases}
    return dict(kind="finish", result=dict(checks=checks, decision=decision,
                                          reasons=["private explanation"], gaps=[]))


def parse(text, aliases=("V1C1",)):
    block = SimpleNamespace(type="output_text",text=text)
    message = SimpleNamespace(type="message",role="assistant",content=[block])
    response = SimpleNamespace(status="completed",output=[message],output_text=text)
    return probe.parse_turn(response,schema_for("evaluate",aliases=aliases)).result


def test_installed_sdk_wire_and_independent_decision_reporting():
    sent = []
    samples = list(probe.cases())
    replies = [answer("V1C1",decision="accept"), answer("V1C1",decision="accept"),
               answer("V1C2","V1C1"), answer("V1C1","V1C2"), answer("V1C1","private"),
               dict(kind="continue",result=None)]

    async def transport(req):
        assert req.url.path=="/v1/responses"
        sent.append(json.loads(req.content))
        if len(sent)>len(replies):
            return httpx2.Response(400,json={"error":dict(code="invalid_json_schema",
                param="text.format.schema",message="private")})
        text = json.dumps(replies[len(sent)-1])
        msg = dict(type="message",role="assistant",content=[dict(type="output_text",text=text)])
        return httpx2.Response(200,json=dict(status="completed",output=[msg]))

    async def run():
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(transport),trust_env=False)
        async with AsyncOpenAI(base_url="https://example.invalid/v1",api_key="offline",
                               http_client=http,max_retries=0) as client:
            return [await probe.sample(client,"offline",case,5)
                    for case in samples+[samples[0]]*3]

    rows = asyncio.run(run())
    assert len(sent)==7 and [s[0] for s in samples]==["pass","fail","pass","fail"]
    for i,(plan,prompt,turn) in enumerate(samples):
        body = sent[i]
        assert body==dict(model="offline",store=False,input=[dict(role="user",content=prompt)],
                          **contract("evaluate",turn))
        fmt = body["text"]["format"]
        assert fmt["type"]=="json_schema" and fmt["strict"] is True and fmt["name"]=="evaluate"
        schema = fmt["schema"]
        Draft202012Validator.check_schema(schema)
        defs = schema["$defs"]
        for obj in [schema,*defs.values()]:
            assert obj["additionalProperties"] is False
            assert set(obj["required"])==set(obj["properties"])
        expected = ["V1C1"] if i<2 else ["V1C1","V1C2"]
        assert defs["Checks"]["required"]==expected
        assert all(v=={"$ref":"#/$defs/Slot"} for v in defs["Checks"]["properties"].values())
        fields = Assessment.model_json_schema()["properties"]
        assert defs["Slot"]["properties"]=={k:v for k,v in fields.items() if k!="ref"}
        records = json.loads(prompt.split("Records: ")[1])
        assert [r["id"] for r in records]==expected and all(r["plan"]==plan for r in records)
        assert "redesign" not in prompt and "checks[0].ref" not in prompt
        assert rows[i]["valid"] and rows[i]["aliases"]==expected
    assert [r["consistency"] for r in rows[:4]]==[
        "accepted_passing_checks","accepted_failed_check","withheld_on_pass_review","withheld_on_failure"]
    assert rows[4]["http_status"]==200 and not rows[4]["valid"]
    assert rows[4]["category"]=="extra_forbidden"
    assert rows[5]["category"]=="expected_finish" and not rows[5]["valid"]
    assert rows[6]["http_status"]==400 and rows[6]["code"]=="invalid_json_schema"
    assert "private" not in json.dumps(rows)


def test_binding_uses_keys_and_exact_current_snapshot():
    aliases = ("V2C1","V2C2")
    result = parse(json.dumps(answer(*reversed(aliases))),aliases)
    assert [(a.ref,a.semantics) for a in result.checks]==[(a,"interpret "+a) for a in aliases]
    with pytest.raises(ValidationError):
        parse(json.dumps(answer("V2C1")),aliases)
    for snapshot in ((),("V1C1","V1C1")):
        with pytest.raises(ValueError):
            schema_for("evaluate",aliases=snapshot)


@pytest.mark.parametrize("bad",[
    "missing","extra","stale","wrong_case","observation","legacy_list","embedded_ref",
    "semantics","plan","constraints","timing","reasons","decision","gaps","extra_result",
])
def test_native_and_local_reject_invalid_contract(bad):
    packet = answer("V1C1")
    result = packet["result"]
    checks = result["checks"]
    slot = checks["V1C1"]
    if bad=="missing":
        checks.clear()
    elif bad=="extra":
        checks["V1C2"] = slot
    elif bad in ("stale","wrong_case","observation"):
        checks[{"stale":"V2C1","wrong_case":"v1c1","observation":"O1"}[bad]] = checks.pop("V1C1")
    elif bad=="legacy_list":
        result["checks"] = [dict(ref="V1C1",**slot)]*3
    elif bad=="embedded_ref":
        slot["ref"] = "V1C1"
    elif bad=="extra_result":
        result["extra"] = "private"
    elif bad in slot:
        del slot[bad]
    else:
        del result[bad]
    schema = schema_for("evaluate",aliases=("V1C1",)).model_json_schema()
    assert not Draft202012Validator(schema).is_valid(packet)
    with pytest.raises(ValidationError):
        parse(json.dumps(packet))


@pytest.mark.parametrize("field",["V1C1","plan","decision"])
def test_duplicate_keys_rejected_before_binding(field):
    raw = json.dumps(answer("V1C1"))
    key = json.dumps(field)+":"
    # A last-value-wins decoder would hide this first entry.
    with pytest.raises(probe.CheckError,match="duplicate_key"):
        parse(raw.replace(key,key+"null,"+key,1))


def test_complete_turn_and_recommendation_still_required():
    assert parse('{"kind":"continue","result":null}') is None
    with pytest.raises(ValidationError):
        parse('{"kind":"finish","result":null}')
    packet = answer("V1C1",decision="accept")
    packet["result"]["gaps"] = ["unresolved"]
    with pytest.raises(ValidationError):
        parse(json.dumps(packet))
