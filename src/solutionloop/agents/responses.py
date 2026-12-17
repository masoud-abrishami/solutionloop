"""University Responses protocol. No transport payloads in diagnostics."""
import asyncio
import json
import os
import re

from pydantic import ValidationError

from ..domain.records import (Assessment, Evaluation, Gap, InvariantError, Limits,
                              Recommendation, Turn, require, resolve_checks, verification_alias)
from ..sqlite_lab.scenario import EVALUATION_RULES, REWRITE_PROPOSAL
from .schemas import Slot, contract, schema_for

URL = "https://api.lehmus-ai.oulu.fi/v1/responses"
DEFAULT_TIMEOUT = Limits().provider_seconds


def timeout_kind(exc):
    """The SDK wraps transport exceptions. Never log the exception message."""
    import httpx2
    from openai import APITimeoutError
    for cause in (exc, exc.__cause__):
        for cls, label in ((httpx2.ConnectTimeout,"connect"), (httpx2.ReadTimeout,"read"),
                           (httpx2.WriteTimeout,"write"), (httpx2.PoolTimeout,"pool")):
            if isinstance(cause,cls):
                return label
    if isinstance(exc,(APITimeoutError,TimeoutError,httpx2.TimeoutException)):
        return "unspecified_timeout"
    return None

_CODES = {
    "invalid_request_error", "invalid_parameter", "invalid_value", "unsupported_value",
    "unsupported_parameter", "unknown_parameter", "missing_required_parameter",
    "invalid_type", "invalid_function_parameters", "invalid_json_schema",
    "invalid_tool_choice", "context_length_exceeded", "model_not_found",
    "rate_limit_exceeded", "invalid_api_key", "insufficient_quota", "server_error",
}
_PARAM = re.compile(
    r"(?:model|store|tool_choice|input|tools|text)"
    r"(?:\[\d{1,3}\]|\.(?:\d{1,3}|function|parameters|properties|required|name|type|"
    r"additionalProperties|description|strict|schema|format|content|role|arguments|call_id)){0,8}"
)


def provider_error(exc, stage):
    """Allow only known protocol labels. Never log messages, headers or body text."""
    status = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    fields = body if isinstance(body, dict) else {}
    if isinstance(fields.get("error"), dict):
        fields = fields["error"]
    code = getattr(exc, "code", None) or fields.get("code")
    param = getattr(exc, "param", None) or fields.get("param")
    return dict(stage=stage,
                http_status=status if type(status) is int and 400 <= status <= 599 else None,
                code=code if isinstance(code, str) and code in _CODES else None,
                param=param if isinstance(param, str) and _PARAM.fullmatch(param) else None)


def configuration():
    require(os.getenv("LEHMUS_RESPONSES_URL") == URL)
    model = os.getenv("LEHMUS_MODEL", "").strip()
    key = os.getenv("LEHMUS_API_KEY", "").strip()
    require(model and key and key not in model and len(model) <= 128)
    return model, key


def client_for(key):
    import httpx2
    from openai import AsyncOpenAI
    return AsyncOpenAI(api_key=key, base_url=URL.removesuffix("responses"),
                       timeout=DEFAULT_TIMEOUT, max_retries=0,
                       http_client=httpx2.AsyncClient(trust_env=False, follow_redirects=False))


class CheckError(ValueError):
    def __init__(self, validator, category, path="root"):
        super().__init__(category)
        self.detail = dict(validator=validator, category=category, path=path)


def validation_detail(role, exc, rewrite=False):
    """Only expose known schema names and fixed labels, never inputs or messages."""
    if isinstance(exc, (CheckError, InvariantError)):
        return exc.detail
    if isinstance(exc, json.JSONDecodeError):
        return dict(validator="json.loads", category="invalid_json", path="root")
    if isinstance(exc, ValidationError):
        error = exc.errors(include_input=False, include_context=False, include_url=False)[0]
        if role=="evaluate":
            # Dynamic keys, including any invented alias, stay out of diagnostics.
            fields = set(Turn.model_fields) | set(Evaluation.model_fields) | set(Slot.model_fields)
        else:
            schema = schema_for(role,rewrite).model_json_schema()
            fields = {name for obj in [schema, *schema["$defs"].values()]
                      for name in obj.get("properties", {})}
        loc = error["loc"]
        # Pydantic reports each failed union alternative. Select the branch
        # indicated by field presence, never log input values or unknown keys.
        if len(loc)>1 and loc[1] in ("Diagnosis","Proposal","Rewrite","Gap","DesignGap"):
            errors = exc.errors(include_input=False,include_context=False,include_url=False)
            if any(e["loc"]==("result",loc[1],"gap") and e["type"]=="extra_forbidden"
                   for e in errors):
                error = next(e for e in errors if e["loc"][:2]in (("result","Gap"),("result","DesignGap")))
            loc = ("result",*error["loc"][2:])
        path = ".".join(str(k) if isinstance(k, int) or k in fields else "other" for k in loc)
        validator = "pydantic"
        if error["type"] == "value_error":
            validator = {"root":"Turn.complete", "result.index":"Index.unique",
                         "result":"Recommendation.coherent" if role=="evaluate" else validator}.get(path or "root",validator)
        category = error["type"]
        if validator == "Turn.complete":
            # Inspect only the failed envelope. Never return the input or its contents.
            turn = exc.errors(include_context=False, include_url=False)[0].get("input")
            if isinstance(turn,dict) and "result" in turn:
                if turn.get("kind")=="finish" and turn["result"] is None:
                    category = "finish_without_result"
                elif turn.get("kind")=="continue" and turn["result"] is not None:
                    category = "continue_with_result"
        elif validator == "Recommendation.coherent":
            # Report only the violated rule, never the submitted reasons or gaps.
            result = exc.errors(include_context=False, include_url=False)[0].get("input")
            if isinstance(result, dict) and "gaps" in result:
                if result.get("decision") == "accept" and result["gaps"]:
                    category = "accept_with_gaps"
                elif result.get("decision") == "insufficient" and not result["gaps"]:
                    category = "insufficient_without_gaps"
        return dict(validator=validator, category=category, path=path or "root")
    return dict(validator="unknown", category="unexpected", path="root")


def unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise CheckError("unique", "duplicate_key")
    return dict(pairs)


def parse_turn(response, turn):
    if response.status != "completed" or not response.output or len(response.output) > 32:
        raise CheckError("parse_turn","incomplete_or_invalid_output","output")
    messages = [i for i in response.output if i.type != "reasoning"]
    if len(messages) != 1 or messages[0].type != "message":
        raise CheckError("parse_turn","expected_one_message","output")
    msg = messages[0]
    if msg.role != "assistant" or getattr(msg, "status", None) not in (None, "completed"):
        raise CheckError("parse_turn","invalid_message","output.message")
    if not msg.content or len(msg.content) > 32 or not all(
            b.type == "output_text" and isinstance(b.text, str) for b in msg.content):
        raise CheckError("parse_turn","invalid_text_blocks","output.message.content")
    if sum(len(b.text) for b in msg.content) > 32768:
        raise CheckError("parse_turn","oversized_text","output_text")
    raw = "".join(b.text for b in msg.content)
    if raw != response.output_text:
        raise CheckError("parse_turn","aggregate_mismatch","output_text")
    json.loads(raw, object_pairs_hook=unique)
    parsed = turn.model_validate_json(raw)
    result = parsed.result
    if isinstance(result,Recommendation):
        # Restore the internal references only from explicitly validated keys.
        checks = tuple(Assessment(ref=alias, **fields)
                       for alias, fields in result.checks.model_dump().items())
        answer = Evaluation(**result.model_dump(exclude={"checks"}), checks=checks)
        return Turn[Evaluation](kind=parsed.kind,result=answer)
    return parsed


def exercise(role, rewrite=False):
    completion = ("Synthetic case. Return kind finish with a complete, non-null result. "
                  "All required observations are supplied. ")
    if rewrite:
        require(role=="design")
        observation = dict(id="O1", source="schema", observation={"orders": "id INTEGER PRIMARY KEY"},
                           success=True, truncated=False)
        return (completion + REWRITE_PROPOSAL +
                " Return only the id column for every order exactly once. "
                "In the evidence array, cite the supplied observation id exactly once, "
                "verbatim, with no other entries. " +
                json.dumps({"observations": [observation]}), observation["id"])
    ref = verification_alias(1,1) if role == "evaluate" else "O1"
    context = ("A rare customer_id equality lookup must use an indexed search on events. "
               "Columns are id, customer_id, kind and occurred_at. ")
    tasks = {
        "diagnose": "Rank supported findings. Each finding must cite only the exact observation id "
                    "in evidence. Describe uncertainty in words. There are no material gaps. "
                    "Return findings only.",
        "design": "Propose one ordinary index, citing only the exact observation id. Include the index and its rationale.",
        "evaluate": ("Independently assess the proposed index on kind against the lookup "
                     "requirement using the supplied verification result. " + EVALUATION_RULES),
    }
    observation = (dict(id=ref, semantics="pass", plan="fail", constraints="pass", timed=True)
                   if role == "evaluate" else
                   dict(id=ref, source="plan", observation="SCAN events", success=True))
    return completion + context + tasks[role] + " " + json.dumps(observation), ref


def check_result(role, result, ref, rewrite=False):
    if result is None:
        raise CheckError("exercise","expected_finish","kind")
    if role == "diagnose":
        if isinstance(result,Gap):
            raise CheckError("exercise","unsupported_diagnosis","result.gap")
        for i, finding in enumerate(result.findings):
            if finding.evidence != (ref,):
                raise CheckError("exercise","invalid_reference",f"result.findings.{i}.evidence")
    elif role == "design":
        if isinstance(result,Gap):
            raise CheckError("exercise","missing_proposal","result.query" if rewrite else "result.index")
        if result.evidence != (ref,):
            category = "invalid_reference"
            if rewrite:
                if len(set(result.evidence)) != len(result.evidence):
                    category = "duplicate_reference"
                elif ref in result.evidence:
                    category = "additional_reference"
                else:
                    category = "unknown_reference"
            raise CheckError("exercise",category,"result.evidence")
    else:
        resolve_checks(tuple(item.ref for item in result.checks), {ref:ref})
        if result.decision == "accept":
            raise CheckError("exercise","accepted_failed_check","result.decision")


async def check_schemas(seconds=DEFAULT_TIMEOUT):
    model, key = configuration()
    success = True
    async with client_for(key) as client:
        variants = [("diagnose",False),("design",False),("evaluate",False),("design",True)]
        for role,rewrite in variants:
            label = "design_rewrite" if rewrite else role
            prompt, ref = exercise(role,rewrite)
            turn = schema_for(role,rewrite,(ref,) if role=="evaluate" else ())
            stage = label + ".schema_request"
            start = asyncio.get_running_loop().time()
            deadline = asyncio.timeout(seconds)
            try:
                async with deadline:
                    response = await client.responses.create(
                        model=model, store=False, timeout=seconds, **contract(role,turn),
                        input=prompt)
                if deadline.expired() or asyncio.get_running_loop().time()-start >= seconds:
                    raise TimeoutError()
                stage = label + ".schema_validation"
                result = parse_turn(response,turn).result
                print("PASS native schema and strict parsing", label)
                stage = label + ".exercise_semantics"
                check_result(role, result, ref, rewrite)
                print("PASS exercise semantics", label)
            except Exception as exc:
                success = False
                detail = (provider_error(exc, stage) if stage.endswith(".schema_request")
                          else dict(stage=stage, **validation_detail(role, exc,rewrite)))
                if stage.endswith(".schema_request"):
                    detail.update(error=type(exc).__name__,timeout_seconds=seconds,
                                  elapsed_ms=round((asyncio.get_running_loop().time()-start)*1000),
                                  timeout_kind="request_deadline" if deadline.expired() else timeout_kind(exc))
                print("FAIL", label, json.dumps(detail))
    return 0 if success else 1
