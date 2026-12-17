"""Isolated paired Responses experiment. Never dispatch returned calls."""
import asyncio
import json
import logging
import sys
from time import monotonic

from src.solutionloop.agents.adk import declaration, extract_call
from src.solutionloop.agents.responses import (
    CheckError, DEFAULT_TIMEOUT, client_for, configuration, provider_error, timeout_kind,
)
from src.solutionloop.domain.records import Limits
from src.solutionloop.sqlite_lab.scenario import INSTRUCTIONS
from src.solutionloop.sqlite_lab.tools import READ

FLAG = "parallel_tool_calls"
CASES = (
    "An ordered customer lookup is slow. Investigate both the access plan and available indexes.",
    "Totals may multiply across joins. Investigate the table schema and sample results.",
    "Membership counts differ on expiration day. Investigate the schema and boundary rows.",
    "An ordered lookup scans many events. Check schema, indexes and plan before concluding.",
)


def request(model, case, constrained):
    prompt = (INSTRUCTIONS["diagnose"] + " Choose exactly one function in tool-selection turns. "
              "Select the first probe now. Reply with a function call only. " + case)
    params = dict(model=model, store=False, input=[dict(role="user",content=prompt)],
                  tools=[declaration(name) for name in READ])
    if constrained:
        params[FLAG] = False
    return params


def inspect_response(response):
    output = getattr(response, "output", None)
    count = (sum(getattr(item,"type",None) == "function_call" for item in output)
             if isinstance(output,list) else None)
    try:
        extract_call(response, READ, set())
        category = "valid_single"
    except CheckError as exc:
        category = exc.detail["category"]
    except Exception:
        category = "malformed_response"
    return dict(calls=count, category=category)


async def sample(client, params, timeout):
    start = monotonic()
    result = dict(http_status=None, calls=None, category="request_error")
    try:
        async with asyncio.timeout(timeout):
            raw = await client.responses.with_raw_response.create(timeout=timeout, **params)
            result.update(http_status=raw.status_code, category="malformed_response")
            response = raw.parse()
            result.update(inspect_response(response))
            echo = getattr(response, FLAG, None)
            result["echo"] = echo if type(echo) is bool else None
    except Exception as exc:
        if result["http_status"] is None:
            detail = provider_error(exc, "tool_selection")
            body = getattr(exc,"body",None)
            if isinstance(body,dict):
                body = body.get("error",body)
            if (getattr(exc,"param",None)==FLAG or
                    isinstance(body,dict) and body.get("param")==FLAG):
                detail["param"] = FLAG
            result.update(detail, timeout=timeout_kind(exc))
    result["latency_ms"] = round((monotonic()-start)*1000)
    return result


async def main():
    model,key = configuration()
    deadline = monotonic()+Limits().seconds
    valid = True
    async with client_for(key) as client:
        for i,case in enumerate(CASES):
            for constrained in ((False,True) if i%2==0 else (True,False)):
                remaining = deadline-monotonic()
                if remaining<=0:
                    print('{"stop":"deadline"}')
                    return 2
                row = await sample(client,request(model,case,constrained),min(DEFAULT_TIMEOUT,remaining))
                print(json.dumps(dict(pair=i+1,arm="false" if constrained else "omitted",**row)),
                      flush=True)
                if row["category"]=="request_error":
                    return 2
                if constrained and (row["category"]!="valid_single" or row.get("echo") is True):
                    valid = False
    return 0 if valid else 1


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    if sys.argv[1:] != ["--live"]:
        sys.exit("Use --live for up to eight independent university requests.")
    try:
        sys.exit(asyncio.run(main()))
    except Exception:
        sys.exit("Stopped: check university configuration and local dependencies.")
