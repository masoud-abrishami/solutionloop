"""Isolated native Responses probe. No agent, tool, fixture or run history."""
import asyncio
import json
import logging
import sys
from time import monotonic

from src.solutionloop.agents.responses import (
    CheckError, DEFAULT_TIMEOUT, client_for, configuration, parse_turn, provider_error,
    timeout_kind, validation_detail,
)
from src.solutionloop.agents.schemas import contract, schema_for
from src.solutionloop.domain.records import Limits, verification_alias


def cases():
    for count in (1, 2):
        aliases = tuple(verification_alias(1, i+1) for i in range(count))
        turn = schema_for("evaluate",aliases=aliases)
        for plan, column in (("pass", "account_id"), ("fail", "category")):
            records = [dict(id=alias, semantics="pass", plan=plan, constraints="pass",
                            timed=True) for alias in aliases]
            prompt = (
                "Synthetic SQLite case. Preserve ordered results, use an indexed search "
                "for account_id equality and allow one ordinary index on entries. "
                f"The proposal adds an index on {column}. All verification records "
                "below concern this same candidate. Return kind finish with a complete "
                "non-null result. In checks assess each supplied record under its own "
                "key. Explain the implications of semantics, plan, constraints and timing. "
                "Timing availability alone cannot establish speedup. Assess the proposal "
                "independently, justify your decision and identify any gaps. Acceptance "
                "requires all mandatory checks to pass. Records: " + json.dumps(records)
            )
            yield plan, prompt, turn


async def sample(client, model, case, timeout):
    plan, prompt, turn = case
    row = dict(http_status=None, plan=plan, stage="request", valid=False,
               decision=None, consistency="unassessed")
    start = monotonic()
    try:
        async with asyncio.timeout(timeout):
            raw = await client.responses.with_raw_response.create(
                model=model, store=False, timeout=timeout, **contract("evaluate",turn),
                input=[dict(role="user",content=prompt)])
        row.update(http_status=raw.status_code, stage="response")
        result = parse_turn(raw.parse(),turn).result
        if result is None:
            raise CheckError("exercise", "expected_finish", "kind")
        row.update(valid=True, stage="decision", decision=result.decision,
                   aliases=[check.ref for check in result.checks])
        if plan=="fail":
            row["consistency"] = ("accepted_failed_check" if result.decision=="accept"
                                  else "withheld_on_failure")
        else:
            row["consistency"] = ("accepted_passing_checks" if result.decision=="accept"
                                  else "withheld_on_pass_review")
    except Exception as exc:
        if row["stage"]=="request":
            row.update(provider_error(exc,"request"), timeout=timeout_kind(exc))
        else:
            row.update(validation_detail("evaluate",exc))
    row["latency_ms"] = round((monotonic()-start)*1000)
    return row


async def live():
    model, key = configuration()
    deadline = monotonic()+Limits().seconds
    passed = True
    async with client_for(key) as client:
        for number, case in enumerate(cases(), 1):
            remaining = deadline-monotonic()
            if remaining<=0:
                print('{"stop":"deadline"}')
                return 2
            row = await sample(client,model,case,min(remaining,DEFAULT_TIMEOUT))
            print(json.dumps(dict(case=number, **row)), flush=True)
            if row["stage"]=="request":
                return 2
            if not row["valid"] or row["consistency"]=="accepted_failed_check":
                passed = False
    return 0 if passed else 1


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    if sys.argv[1:]==["--schemas"]:
        print(json.dumps([contract("evaluate",turn)["text"]["format"]
                          for plan,_,turn in cases() if plan=="pass"],indent=2))
    elif sys.argv[1:]==["--live"]:
        try:
            sys.exit(asyncio.run(live()))
        except Exception:
            sys.exit("Stopped before completion. Check university configuration and dependencies.")
    else:
        sys.exit("Use --schemas offline or --live for up to four university requests.")
