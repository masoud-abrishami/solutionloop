import asyncio
from contextlib import asynccontextmanager
import json
import pytest
from pydantic import ValidationError
from types import SimpleNamespace as Item
from solutionloop.agents import responses
from solutionloop.agents.responses import parse_turn, configuration
from solutionloop.agents.schemas import contract, schema_for


def test_endpoint(monkeypatch):
    monkeypatch.setenv("LEHMUS_RESPONSES_URL","https://invalid.example")
    with pytest.raises(ValueError):
        configuration()


@pytest.mark.parametrize("text", ["", "not json", '{"kind":"finish","result":null}',
    '{"kind":"continue","kind":"continue","result":null}'])
def test_invalid(text):
    r = Item(status="completed",output=[Item(type="message", role="assistant",
        content=[Item(type="output_text",text=text)])], output_text=text)
    with pytest.raises(ValueError):
        parse_turn(r,schema_for("diagnose"))


def response(raw):
    return Item(status="completed",output=[Item(type="message", role="assistant",
                content=[Item(type="output_text",text=raw)])], output_text=raw)


@pytest.mark.parametrize("raw,category,path", [
    ("private", "invalid_json", "root"),
    ('{"kind":"finish","kind":"continue","result":null}', "duplicate_key", "root"),
    ('{"kind":"private","result":null}', "literal_error", "kind"),
    ('{"kind":"finish","result":null}', "Turn.complete", "root"),
    ('{"kind":"finish","result":{"supported":true,"findings":[],"gaps":[]}}',
     "too_short", "result.findings"),
    ('{"kind":"finish","result":{"supported":true,"findings":[{"claim":"private","uncertainty":"x","evidence":null}],"gaps":[]}}',
     "tuple_type", "result.findings.0.evidence"),
    ('{"kind":"continue","result":null,"private":1}', "extra_forbidden", "other"),
])
def test_safe_schema_errors(raw, category, path):
    from solutionloop.agents.responses import validation_detail
    with pytest.raises(ValueError) as error:
        parse_turn(response(raw),schema_for("diagnose"))
    detail = validation_detail("diagnose", error.value)
    assert category in detail.values() and detail["path"] == path
    assert "private" not in str(detail)


def test_aggregation_error():
    from solutionloop.agents.responses import validation_detail
    r = response("private")
    r.output_text = ""
    with pytest.raises(ValueError) as error:
        parse_turn(r,schema_for("diagnose"))
    assert validation_detail("diagnose", error.value)["category"] == "aggregate_mismatch"


def test_every_finding_must_cite_only_supplied_evidence():
    from solutionloop.agents.responses import exercise, check_result, validation_detail
    prompt, ref = exercise("diagnose")
    assert ref in prompt and ref=="O1"
    def diagnosis(ids):
        findings = [dict(claim="scan",uncertainty="timing unknown",evidence=refs)
                    for refs in [[ref], ids]]
        raw = json.dumps(dict(kind="finish", result=dict(findings=findings)))
        return parse_turn(response(raw),schema_for("diagnose")).result
    check_result("diagnose",diagnosis([ref]),ref)
    for bad in [["private"],[ref,"private"],[ref,ref]]:
        with pytest.raises(ValueError) as error:
            check_result("diagnose",diagnosis(bad),ref)
        detail = validation_detail("diagnose",error.value)
        assert detail["path"]=="result.findings.1.evidence" and "private" not in str(detail)


def test_valid_turn_can_fail_exercise():
    from solutionloop.agents.responses import check_result, validation_detail
    turn = parse_turn(response('{"kind":"continue","result":null}'),schema_for("diagnose"))
    with pytest.raises(ValueError) as error:
        check_result("diagnose",turn.result,"unused")
    assert validation_detail("diagnose",error.value)["category"] == "expected_finish"


@pytest.mark.parametrize("kind", ["unknown","duplicate","padding","stale","wrong_case","missing"])
def test_exercise_check_must_be_exact(kind):
    from solutionloop.agents.responses import exercise, CheckError
    prompt, ref = exercise("evaluate")
    assert ref in prompt and len(ref)<10
    ids = {"unknown":[ref,"private"],"duplicate":[ref,ref,ref],"padding":[" "+ref],
           "stale":["V2C1"],"wrong_case":[ref.lower()],"missing":[]}[kind]
    slot = json.dumps(dict(semantics="same",plan="scan",constraints="allowed",timing="measured"))
    # Construct raw member pairs so a duplicate cannot disappear in a Python dict.
    members = ",".join(json.dumps(key)+":"+slot for key in ids)
    raw = ('{"kind":"finish","result":{"decision":"redesign","reasons":["plan"],'
           '"gaps":[],"checks":{'+members+'}}}')
    turn = schema_for("evaluate",aliases=(ref,))
    if kind=="duplicate":
        with pytest.raises(CheckError,match="duplicate_key"):
            parse_turn(response(raw),turn)
    else:
        with pytest.raises(ValidationError) as err:
            parse_turn(response(raw),turn)
        detail = responses.validation_detail("evaluate",err.value)
        assert detail["path"].startswith("result.checks") and "private" not in str(detail)


@pytest.mark.parametrize("decision,gaps,category", [
    ("accept", ["private gap"], "accept_with_gaps"),
    ("insufficient", [], "insufficient_without_gaps"),
])
def test_slot_shape_and_recommendation_are_independent(decision, gaps, category):
    turn = schema_for("evaluate",aliases=("V2C1",))
    slot = dict(semantics="equal",plan="search",constraints="allowed",timing="measured")
    packet = dict(kind="finish",result=dict(checks={"V2C1":slot},decision=decision,
                                            gaps=gaps,reasons=["private reason"]))
    with pytest.raises(ValidationError) as err:
        parse_turn(response(json.dumps(packet)),turn)
    assert responses.validation_detail("evaluate",err.value)==dict(
        validator="Recommendation.coherent",category=category,path="result")
    del slot["plan"]
    with pytest.raises(ValidationError) as err:
        parse_turn(response(json.dumps(packet)),turn)
    assert responses.validation_detail("evaluate",err.value)==dict(
        validator="pydantic",category="missing",path="result.checks.other.plan")


@pytest.mark.parametrize("decision,gaps,target", [
    ("accept", [], "final"),
    ("insufficient", ["Missing policy"], "INSUFFICIENT_EVIDENCE"),
    ("redesign", [], "design"),
    ("rediagnose", ["Unsupported premise"], "diagnose"),
])
def test_passing_checks_preserve_evaluator_judgment(decision, gaps, target):
    from solutionloop.domain.decisions import route
    slot = dict(semantics="equal", plan="search", constraints="allowed", timing="measured")
    result = dict(checks={"V2C1": slot}, decision=decision, gaps=gaps,
                  reasons=["The index adds storage overhead."])
    msg = response(json.dumps(dict(kind="finish", result=result)))
    answer = parse_turn(msg, schema_for("evaluate", aliases=("V2C1",))).result
    assert answer.decision == decision and answer.gaps == tuple(gaps)
    assert answer.reasons == tuple(result["reasons"]) and answer.checks[0].ref == "V2C1"
    assert route(answer.decision, "pass") == target


@pytest.mark.parametrize("keys", [("V1C1",), ("V2C1", "V1C1")])
def test_revised_evaluation_rejects_prior_assessment(keys):
    slot = dict(semantics="equal", plan="search", constraints="allowed", timing="measured")
    result = dict(checks=dict.fromkeys(keys, slot), decision="accept", gaps=[], reasons=["private"])
    msg = response(json.dumps(dict(kind="finish", result=result)))
    with pytest.raises(ValidationError) as err:
        parse_turn(msg, schema_for("evaluate", aliases=("V2C1",)))
    detail = responses.validation_detail("evaluate", err.value)
    assert detail["validator"] == "pydantic" and detail["path"] == "result.checks.other"
    assert detail["category"] in ("missing", "extra_forbidden")


@pytest.mark.parametrize("aliases",[("V1C1","unknown"),("V1C1",)*3])
def test_retired_p1_assessment_arrays_rejected(aliases):
    checks = [dict(ref=a,semantics="same",plan="search",constraints="allowed",timing="measured")
              for a in aliases]
    packet = dict(kind="finish",result=dict(checks=checks,decision="accept",gaps=[],reasons=["test"]))
    with pytest.raises(ValidationError) as err:
        parse_turn(response(json.dumps(packet)),schema_for("evaluate",aliases=("V1C1",)))
    assert responses.validation_detail("evaluate",err.value)["path"]=="result.checks"


def test_rewrite_exercise_matches_public_schema_observation():
    from solutionloop.application.evidence import Observations
    from solutionloop.domain.records import Evidence
    observations = Observations(lambda *args: None)
    observations.begin("current", ())
    public = observations.issue(Evidence(revision="current", source="schema",
        observation=json.dumps({"orders": "id INTEGER PRIMARY KEY"})))
    prompt, ref = responses.exercise("design", True)
    instruction = prompt[:prompt.index("{")]
    assert json.loads(prompt[len(instruction):]) == {"observations": [public]}
    assert ref == public["id"] == "O1"
    assert "evidence array" in instruction and "observation id exactly once" in instruction
    assert "verbatim" in instruction and "no other entries" in instruction


def test_rewrite_exercise_uses_actual_design_contract():
    from solutionloop.agents.responses import exercise, check_result
    prompt, ref=exercise("design",True)
    assert ref=="O1" and ref in prompt
    proposal=dict(query="SELECT id FROM orders",effects="filter",
                  alternative="view",tradeoff="scan",reason="requirements",evidence=[ref])
    msg=response(json.dumps(dict(kind="finish",result=proposal)))
    check_result("design",parse_turn(msg,schema_for("design",True)).result,ref,rewrite=True)
    with pytest.raises(ValueError):
        parse_turn(msg,schema_for("design"))


@pytest.mark.parametrize("citations,category", [
    (["O1", "O1"], "duplicate_reference"),
    (["private", "O1"], "additional_reference"),
    (["private"], "unknown_reference"),
    (["o1"], "unknown_reference"),
    (["O1 "], "unknown_reference"),
    ([], "too_short"),
])
def test_rewrite_exercise_rejects_bad_citations_safely(citations, category):
    _, ref = responses.exercise("design", True)
    proposal = dict(query="SELECT id FROM orders", effects="private", alternative="private",
                    tradeoff="private", reason="private", evidence=citations)
    msg = response(json.dumps(dict(kind="finish", result=proposal)))
    with pytest.raises(ValidationError if not citations else responses.CheckError) as err:
        result = parse_turn(msg, schema_for("design", True)).result
        responses.check_result("design", result, ref, rewrite=True)
    detail = responses.validation_detail("design", err.value, rewrite=True)
    assert detail == dict(validator="exercise" if citations else "pydantic",
                          category=category, path="result.evidence")


def test_exercises_share_completion_and_production_requirements():
    from solutionloop.sqlite_lab.scenario import INSTRUCTIONS, EVALUATION_RULES, REWRITE_PROPOSAL
    for role,rewrite in (("diagnose",False),("design",False),("evaluate",False),("design",True)):
        prompt,_=responses.exercise(role,rewrite)
        assert "Return kind finish with a complete, non-null result." in prompt
    prompt,ref=responses.exercise("evaluate")
    assert EVALUATION_RULES in prompt and EVALUATION_RULES in INSTRUCTIONS["evaluate"]
    assert "Recommend accept only if all pass." in prompt
    assert "For accept, gaps must be an empty array." in EVALUATION_RULES
    assert "For insufficient, the gaps array must identify at least one unresolved issue." in EVALUATION_RULES
    assert "Put non-blocking limitations and tradeoffs in reasons." in EVALUATION_RULES
    assert "Call verify first" not in prompt and "redesign" not in prompt
    assert json.loads(prompt[prompt.index("{"):])==dict(
        id=ref,semantics="pass",plan="fail",constraints="pass",timed=True)
    prompt,_=responses.exercise("design",True)
    assert REWRITE_PROPOSAL in prompt and "SELECT id FROM" not in prompt
    assert all(field in prompt for field in ("query","effects","tradeoff","alternative","reason","evidence"))


@pytest.mark.parametrize("kind,category",[
    ("finish","finish_without_result"),("continue","continue_with_result")])
def test_turn_mismatch_keeps_strict_validation_and_safe_labels(kind,category):
    result=None if kind=="finish" else dict(query="private",effects="private",
        alternative="private",tradeoff="private",reason="private",evidence=["O1"])
    with pytest.raises(ValidationError) as err:
        parse_turn(response(json.dumps(dict(kind=kind,result=result))),schema_for("design",True))
    assert responses.validation_detail("design",err.value,True)==dict(
        validator="Turn.complete",category=category,path="root")


@pytest.mark.parametrize("rewrite,path",[(False,"result.index"),(True,"result.query")])
def test_missing_proposal_path(rewrite,path):
    gap=dict(gap="private",reason="private",disposition="blocked",evidence=["O1"])
    turn=parse_turn(response(json.dumps(dict(kind="finish",result=gap))),schema_for("design",rewrite))
    with pytest.raises(responses.CheckError) as err:
        responses.check_result("design",turn.result,"O1",rewrite=rewrite)
    assert err.value.detail==dict(validator="exercise",category="missing_proposal",path=path)


def test_schema_checks_reject_failed_plan_approval_and_never_retry(monkeypatch,capsys):
    calls=[]
    async def create(**params):
        fmt=params["text"]["format"]
        role=fmt["name"]
        calls.append((role,"Rewrite" in fmt["schema"]["$defs"]))
        if role=="evaluate":
            result=dict(decision="accept",reasons=["private"],gaps=[],checks={
                "V1C1":dict(semantics="pass",plan="fail",constraints="pass",timing="measured")})
            assert params["text"]==contract(role,schema_for(role,aliases=("V1C1",)))["text"]
        elif role=="diagnose":
            result=dict(findings=[dict(claim="scan",uncertainty="limits",evidence=["O2"])])
        else:
            result=None
        return response(json.dumps(dict(kind="finish",result=result)))

    @asynccontextmanager
    async def offline_client(key):
        yield Item(responses=Item(create=create))

    monkeypatch.setattr(responses,"configuration",lambda:("offline","unused"))
    monkeypatch.setattr(responses,"client_for",offline_client)
    assert asyncio.run(responses.check_schemas())==1
    assert calls==[("diagnose",False),("design",False),("evaluate",False),("design",True)]
    output=capsys.readouterr().out
    assert "private" not in output
    failures=[json.loads(line.split(" ",2)[2]) for line in output.splitlines() if line.startswith("FAIL ")]
    assert failures[2]==dict(stage="evaluate.exercise_semantics",validator="exercise",
                            category="accepted_failed_check",path="result.decision")
    assert failures[3]["stage"]=="design_rewrite.schema_validation"
    assert failures[3]["category"]=="finish_without_result"
