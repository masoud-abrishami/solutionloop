# SolutionLoop compatibility spike

Windows offline checks passed. Two owner runs against Lehmus AI with
Qwen3.8-27B used prompt-only JSON. Neither completed all three roles.
The owner then verified native structured output on the same stack.
The submission function mode remains unverified and outside the production baseline.

## Owner-observed native results

The separate capability check printed `PASS capability native` in 1.47 seconds.
Each workflow trial ran independently with native JSON Schema and completed
the tool round trip, strict validation and structured handoffs across all three roles.

| Workflow trial | Result | Seconds | Exit code |
|---|---|---:|---:|
| 1 | PASS | 3.33 | 0 |
| 2 | PASS | 3.21 | 0 |
| 3 | PASS | 3.07 | 0 |

Mean workflow time was 3.20 seconds (9.61 / 3, excluding capability check).
These synthetic trials establish preliminary compatibility only. They do
not establish production reliability, application acceptance, full role
schema support or expected SQLite workflow latency.

## Approved integration baseline

CPython 3.14.8, pip 26.2.1, google-adk 2.16.1 and openai 3.71.0.
Installed wheel metadata requires Python >=3.11 for ADK and >=3.10 for the
SDK. The launcher also lists Python 3.9, below both minimums. The 53 installed
runtime distributions are pinned in requirements.txt, including google-genai
3.10.0, pydantic 2.14.4 and httpx2 2.18.1. Only ADK and openai were requested.
The installed SDK expects httpx2 for its custom client.

The local ResponsesProbe adapter in probe.py implements only this non-streaming
test against the [ADK model interface](https://adk.dev/agents/models/) using
the [OpenAI Python SDK](https://pypi.org/project/openai/) and the
[Responses tool exchange](https://developers.openai.com/api/docs/guides/function-calling).
The [ADK package](https://pypi.org/project/google-adk/) supplies Workflow
and LlmAgent. SequentialAgent emitted a deprecation warning during exploration.
These references describe client capabilities. They cannot establish server support.

## Reproduce from the repository root in PowerShell

For a fresh environment run the first two commands once. The existing .venv
already contains the pinned packages. The lock was captured from that installation.
A second clean installation has not been tested.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r compatibility_spike/requirements.txt
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe compatibility_spike/probe.py --offline
```

For live testing, connect to the university network or VPN. Supply process
environment variables through a secure local session before running --live.
Do not paste keys in command history. The script does not load .env files.

| Variable | Required setting |
|---|---|
| LEHMUS_RESPONSES_URL | https://api.lehmus-ai.oulu.fi/v1/responses |
| LEHMUS_MODEL | Preserve the configured university identifier for Qwen3.8-27B |
| LEHMUS_API_KEY | University-issued secret for the proposed bearer authentication |

Only the exact URL above is accepted. No redirect, environment proxy, Chat
Completions fallback or SDK retry is enabled. Verify authentication, POST
Responses, store=false, completed status, output text, function_call and
function_call_output support live. No model or credentials are assumed.

## Structured output trials

Run this in the configured terminal. The capability check makes one request.
Only the schema supplies the field names. Check a fresh random string and
integer locally. A pass demonstrates one matching output, not proof of
server-side enforcement. HTTP errors alone cannot distinguish unsupported
schema keywords from an unsupported mode, access problems or service faults.

```powershell
$mode = 'native'
.venv\Scripts\python.exe compatibility_spike/probe.py --capability $mode
```

After a pass, run three independent processes with the same mode and model.
Keep all results including failures. Each process generates a new challenge.

```powershell
1..3 | ForEach-Object {
    Write-Output "Trial $_ ($mode)"
    .venv\Scripts\python.exe compatibility_spike/probe.py --live $mode
    Write-Output "Exit $LASTEXITCODE"
}
```

Use [strict Responses text.format](https://developers.openai.com/api/docs/guides/structured-outputs)
on terminal turns. Keep the optional function experiment and synthetic
challenge in this directory. The application must fail closed on invalid
output without prompt-only JSON, fallback, repair or automatic retries.

## Historical checks before native output

| Capability | Observed outcome |
|---|---|
| 1. Framework and adapter imports | PASS offline. pip check also passed. SDK client and in-memory runner with three roles constructed without inference. |
| 2. Basic text | PASS in owner run. |
| 3. ADK Python tool invocation | PASS in owner run. |
| 4. Model uses result | PASS in owner run. The sample packet matched the local digest. |
| 5. Structured agent output | Sample passed once. Second run failed at sample.model_json with json_invalid after 4.96 seconds (exit 1). The precise content defect is unknown. |
| 6. Three sequential agents | First run failed after sample with ValidationError after 5.61 seconds. Origin unknown. Second run stopped before relay. |
| 7. Bounds and sanitized errors | PASS offline for local timeout and redaction. Live provider cancellation untested. |

### Reading a retest

The installed SDK joins all message output_text blocks without separators.
It ignores separate reasoning items and returns empty text if no blocks exist.
Native mode compares this aggregate with the individual blocks and accepts
only one message. Function mode validates the original arguments string.
Both require completed output, strict Packet validation, unique keys, a
4096-character limit and exact semantic agreement. DIAG prints counts and
categories only. An inline reasoning marker differs from a separate reasoning
item. A truncated-looking string is a heuristic unless the provider reports
an incomplete response and a token limit. No raw text is printed.

The revised probe checks the prior canonical packet in each rendered instruction
before inference. A state_handoff failure indicates absent or altered input.
responses_sdk covers provider calls and SDK parsing. model_json identifies
strict Packet validation of returned text. packet_semantics checks token and step.
adk_event_json covers the reconstructed final model event. adk.after_sample
marks the interval before the next adapter call. Use origin to locate framework
errors during that interval. Offline event fixtures test parsing only.

FR-002, FR-006, FR-008, FR-009 and NFR-001 through NFR-005 motivate
observable decisions, controlled tool access, structured handoff, isolated
provider configuration and bounded failure. The probe tests transport and
framework mechanics only. It cannot certify application-level autonomy,
evidence quality, SQL safety, feedback handling or independent verification.

The live path allows one text request plus at most two sample requests and
one each for relay and finish. One zero-argument deterministic tool computes
a digest from a fresh local challenge. The SDK timeout is 25 seconds per
network operation, with a cooperative 150-second overall asyncio deadline.
This is not a hard process kill. Diagnostics report class, stage, selected
module locations and allowlisted validation categories without input values.
Exit codes are 0 for pass, 1 for failure and 2 for missing configuration.
Later checks remain untested if an earlier stage fails. Offline tests use
local SDK content fixtures to check extraction and rejection paths. They
provide no provider compatibility evidence.
## Isolated single-call comparison

Run from the SolutionLoop root using the existing project environment.
The offline transport test checks SDK serialization and redaction.

```powershell
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider compatibility_spike/test_single_call.py
```

In the configured university PowerShell session, run the live comparison once.

```powershell
.venv\Scripts\python.exe -m compatibility_spike.single_call --live
```

The probe makes up to eight independent Responses requests in four pairs.
Each pair uses the same synthetic task, diagnostic instructions and production
read declarations. The flag is omitted or explicitly false in alternating order.
The probe never executes tools or writes a practice history. Each request is
limited to 60 seconds within a 300-second overall allowance. No retries.

Each JSON line records the pair, arm, HTTP status, call count, category,
latency and available safe diagnostics. Echo is the returned boolean when
available. A 2xx status shows request acceptance only. Check all four false
rows for valid_single and compare with the omitted rows. A null count means
unavailable. Zero calls still fail the application contract. Exit 0 means the
false arm produced valid singles without a contrary echo, 1 indicates an
observed mismatch, and 2 indicates an interrupted comparison or request error.
Only a recorded parameter-specific error establishes rejection of the flag.
If both arms always succeed, the effect remains inconclusive.

The owner reported exit 0 on Lehmus with Qwen3.8-27B. All four false-arm
requests returned HTTP 200, echoed false and produced exactly one valid
function call. Latencies were 426, 463, 467 and 425 ms. The visible
omitted-arm responses echoed true and also produced valid single calls.
The owner approved sending false during production tool selection.
This small comparison establishes preliminary compatibility only. It
cannot establish a reduction in failures or guarantee single-call output.

## Closed evaluator assessment probe (Phase 1)

Run from the SolutionLoop root. This standalone experiment uses synthetic
public inputs only. It executes no agents, tools, scenarios or scoring code
and writes no run history. Phase 2 moved the tested schema and parser into
the application. The probe now imports those same production functions.

### Exact request format

Print both complete `text.format` objects locally, including every field
constraint and definition, without loading provider configuration.

```powershell
.\.venv\Scripts\python.exe -B -m compatibility_spike.assessment_slots --schemas
```

Both use `name="evaluate"`, `type="json_schema"` and `strict=true`. The
two-record definition at `schema.$defs.Checks` is

```json
{
  "additionalProperties": false,
  "properties": {
    "V1C1": {"$ref": "#/$defs/Slot"},
    "V1C2": {"$ref": "#/$defs/Slot"}
  },
  "required": ["V1C1", "V1C2"],
  "title": "Checks",
  "type": "object"
}
```

The one-record variant contains only V1C1 in properties and required.
Every object is closed and all declared properties are required.

| Object | Fields |
|---|---|
| Turn | kind (continue or finish), result (Evaluation or null) |
| Evaluation | decision (accept, rediagnose, redesign or insufficient), reasons (one or more texts), gaps (array of texts), checks (Checks) |
| Slot | semantics, plan, constraints and timing, each a text of 1–2048 characters |

All texts use the existing Text limits. The same generated type produces
the schema and validates the reply. The decoder rejects duplicate keys at
every depth. Local Turn and Recommendation validators still enforce their
cross-field rules. The exercise requires a complete finish. Each validated
slot becomes an existing Assessment with its explicit key as ref. Object
order carries no meaning. No field or decision is inferred from the outcome.

### Offline verification

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider --basetemp (Join-Path .venv ("pytest-" + [guid]::NewGuid().ToString("N"))) compatibility_spike/test_assessment_slots.py
```

The installed SDK sends requests to a local mock transport. Tests check
the serialized payload, rejection of malformed assessments and keyed
association after reordering. These tests provide no Lehmus evidence.

### Owner-controlled live check

Use the configured university PowerShell session on the network or VPN.
Run once and retain the four sanitized result lines and exit code.

```powershell
.\.venv\Scripts\python.exe -B -m compatibility_spike.assessment_slots --live; "Exit code $LASTEXITCODE"
```

The fixed order is one passing record, one failed-plan record, two passing
records, then two failed-plan records. Multiple records concern the same
candidate and agree on objective outcomes. All have passing semantics and
constraints with timing available. Requests use the university Responses
client, no storage or retries, 60 seconds per request and a 300-second
overall allowance. A request error stops the probe.

Review HTTP status, local validity, returned aliases, decision, consistency
and latency separately. A 200 response may still fail parsing or coverage.
A complete response accepting a failed plan is reported as valid with
`accepted_failed_check`. Withholding acceptance on a passing case is flagged
for review. Exit 0 means all four complete replies passed the structural
checks with no acceptance of a failed check. Exit 1 indicates an invalid
reply or incorrect approval. Exit 2 indicates a request or deadline stop.
Neither exit 0 nor a valid response establishes the quality of the reasoning
or reliable provider enforcement. Free-text explanations are validated for
presence and length and are never printed.

The owner reported HTTP 200 on all four Phase 1 requests and exit 1. Case 1
failed the existing Recommendation.coherent check at result after slot
validation. The exact rejected recommendation was not retained. Cases 2
and 4 recommended redesign and case 3 recommended acceptance, each with
the required keys. These results support preliminary slot compatibility.
They do not establish end-to-end reliability or guaranteed enforcement.

