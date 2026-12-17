# SolutionLoop

SolutionLoop uses three Google ADK agents to diagnose SQLite problems, propose
a change and evaluate it against independent checks. A human operator can
revise the requirements before the controller accepts a solution.

## Release results

**17 December 2026 · v0.3 · 239 offline tests passed in a clean environment.**

All nine frozen autonomous trials reached their expected outcomes. All six
J1 and P1 candidates passed sealed verification. All three A1 runs stopped
with insufficient evidence about the end-day policy. The review found zero
false acceptances and 25 unsupported material claims. Six of seven empirical
targets were met. Correct executable results can coexist with incorrect
explanations, especially about SQL counts, indexes and untested alternatives.

In separate collaborative practice, P1 demonstrated AC-011 through an
operator-driven index replacement and fresh evaluation. The evaluator
withheld acceptance despite passing development checks. A1 reached sealed
validation after the operator clarified the end-day rule before design.

Start with [clean setup](#practice-checkout), the [nine trial results](IMPLEMENTATION_REPORT.md#frozen-autonomous-evaluation)
and [collaborative acceptance](IMPLEMENTATION_REPORT.md#collaborative-acceptance).
The [specification](SPECIFICATION.md) and [architecture](ARCHITECTURE.md)
define the workflow and acceptance criteria. Private execution histories
and credentials are excluded from the release.

## Current revision

Three ADK roles investigate, design and evaluate. The controller resolves
short O handles, passes cited previews to evaluation, routes factual challenges
and checks a complete bound case inventory before accepting. A design gap
must distinguish investigate from blocked. A verifier alias is valid only
inside its evaluation. Exactly one run-wide semantic correction may consume
one revision and the normal inference, selection and time budgets. This is
limited to a fully inspectable authorized distinct public-read batch or a
single next-unissued observation ordinal in an eligible finish. All calls
in a rejected batch are denied. No SQL rewrite correction, automatic
transport retries or model fallback. See the specification for exact limits.

The evaluator now receives a closed `checks` object with one required key
per current verification result. Each value contains semantics, plan,
constraints and timing explanations. The adapter restores internal assessment
references from those keys. Controller checks and history formats are unchanged.
See the [isolated probe](compatibility_spike/README.md#closed-evaluator-assessment-probe-phase-1)
for the exact schema and preliminary evidence.

## Historical development notes

The following practice results and design decisions predate the final
evaluation. They are excluded from the nine scored trials.

In the four practices immediately before this change, P1 autonomous
submitted an extra unknown reference and P1 collaborative repeated the
same reference three times. Both stopped before freeze. J1 validated after
redesign. A1 explicitly identified the missing end-day rule. The collaborative
operator continued without changing requirements, so that run did not demonstrate AC-011.

The earlier six **pre-revision** autonomous practices met three expected
terminal outcomes. Both P1 proposals validated. J1 and A1 each failed once
on unknown citations. J1 also produced multiple calls despite the requested
restriction. A1 stopped once at the controller gate with incorrect policy
reasoning. None of the three insufficient outcomes at that review included an
agent gap. See [the review](ENGINEERING_REVIEW.md) for run IDs and limitations.

## Earlier live milestone evidence, 16 December 2026

The owner ran P1 practice on Lehmus Qwen3.8-27B. Run
`e7e27102a6b841da8dfa4baf160f5b10` ended VALIDATED (sealed_pass).
Its 26 events show ADK diagnosis using plan, a model proposal for an ordinary
events index on (customer_id, occurred_at, id), and independent evaluation
using verify. The plan showed a full scan and temporary ordering. It did
not establish that every row was sorted or that another index would need
a residual sort. Treat those model claims as unverified. The public plan
changed to an indexed search. Median fetch time was 2.2906 ms before and
0.1866 ms after, with index construction measured separately.

The diagnosis citation, proposal digest, revision, accepted development
check, freeze and sealed check agree. Two development and two disjoint
practice cases passed semantics, plan and constraints. The run recorded
five requests, two tool calls, zero revisions, 21.057 active seconds and
5,874 reported tokens. This supports the M2 live slice only. Earlier failed
runs remain in local history. The latest separate M1 exercise passed parsing
and semantics for diagnosis and design but failed at evaluate.schema_request
without an HTTP status. M1 live sign-off was still open at that point. This practice run
does not establish repeatability, a collaborative demonstration or scored results.

## Development reliability review before experiment freeze

The second live P1 practice run, `dbad635ba5e54ec48022acdd3e8c479f`,
also passed development and sealed verification (28.208 s, 5 requests,
2 tools, no revisions, 6,273 reported tokens). Its evaluator claimed
only the three-column index could avoid a sort. An independent public
fixture check with (customer_id, occurred_at) also produced an indexed
search with no temporary sort node. Citation checks establish reference
integrity only. Review substantive grounding separately, including claims
about alternatives. Role instructions now explicitly distinguish predictions
from measurements. The objective candidate checks are unchanged.

J1 practice `31645f4d9381480aa02f368ae8c1ac12` failed before a candidate.
The times below are offsets from the monotonic event clock and include
adjacent logging and framework overhead. No raw requests were recorded.

| Active seconds | Event |
|---|---|
| 0.405 | Intake revision and fixture recorded |
| 1.325–2.855 | Request 1 selected plan |
| 3.290–3.299 | One observation recorded and returned, with scans of orders and both left joins |
| 3.303–27.424 | Request 2 finished the diagnosis |
| 27.430 | Diagnosis cited the plan and identified join multiplicity and missing zero totals |
| 27.446–52.468 | Request 3 requested a native structured design and raised APITimeoutError |
| 52.472–52.478 | Failure recorded and terminal result persisted |

The baseline SQL supports the multiplication hypothesis. The plan alone
cannot establish the resulting totals or the proposed repair's scan count.
The failure retained one evidence ID and no checks. The two completed requests
reported 2,169 tokens together. The full token total is unknown. The 25.022 s
request interval is consistent with the then configured 25 s SDK timeout,
with approximately 272.554 s of active allowance remaining at request start.
The original transport phase and cause of the delay are unknown. There is
no established link to the earlier synthetic evaluator failure.

Offline reconstruction with the stored public records and pre-change ADK
instructions estimated compact JSON request bytes (excluding HTTP headers).

| First request in role | P1 | J1 |
|---|---:|---:|
| Diagnosis, four available inspection tools | 2,406 | 2,777 |
| Design, native output and no tool declarations | 4,073 | 4,929 |
| Design text format alone, included above | 1,406 | 1,120 |

J1 had longer input, chiefly its diagnosis and query, and a smaller output
schema. Both initial views repeat the requirements in the active revision
and public scenario. No extra J1 model turn, repeated probe or request-size
failure was observed. Keep the two contexts for now.

### J1 evaluation and reference handling

Run `5d5f4a334de64531bc31a563c5b219d6` completed design under the
60-second timeout. The evaluator requested schema information and finished.
There was no verify call, development record or valid alias. Event 23
reported missing_verification before checking the submitted strings.
Their values were never persisted. The run remains FAILED. A separate
offline replay of the digest-checked proposal from event 14 passed semantics,
plan and constraints on all three development cases with timing available.
This replay did not exercise the sealed gate.

The evaluator now calls verify first through ADK. It can request additional
inspection via continue. FR-005 requires independent assessment. The role
contract requires check citations. Copying internal IDs or tracking individual
fixtures is unnecessary. One verify call produces one aggregate record and
one short alias (for example V1C1). The evaluator explains semantics, plan,
constraints and timing for each record, including failed results. The
controller checks exact coverage, order of alias assignment, phase and
candidate binding before resolving references to immutable IDs. Submission
order is free. Prior records remain in history and cannot authorize a verdict.
The reference_review event lists expected aliases and bounded submissions
with unknown strings redacted. A verdict retains the explicit assessments.
Field validation cannot establish the quality of the reasoning. Both objective
gates still apply.

### Contract review after the first validated J1 practice

The owner reported all three synthetic exercises passing. J1 run
`595b7e846c9f48c7a0e2c7196e710320` reached VALIDATED with a sealed pass.
The next two autonomous runs exposed different cross-field failures.

| Run | Last successful observation | Rejected result |
|---|---|---|
| P1 `a5867f2d9d26467baf85e40c21189e2a` | Plan showed scan and temporary ordering, indexes returned an empty list | Event 21, design request 5, Proposal.complete |
| A1 `b0282ed81b9a4bcbbc7ff3719c21c406` | Plan showed a memberships scan | Event 9, diagnosis request 2, Diagnosis.coherent |

Both failed before candidate creation. The rejected values were never
persisted. The old native schemas permitted combinations that local model
validators rejected. The P1 exercise always requested a concrete design
with one citation. It did not cover a two-probe handoff or unresolved policy.

The diagnostic result now contains ranked findings or a specific gap.
The design result contains a complete index or query proposal or a gap.
Each gap requires a missing fact, a reason and current observation IDs.
These alternatives are separate closed objects under result.anyOf.
Continue still requires a null result. Mixed replies fail validation.
Previous run files retain their original shapes.

For A1 inspect the actual diagnosis in the CLI. A successful gap demonstration
requires the agent to explain why the expiration boundary needs clarification
and cite a probe. The controller independently blocks an unresolved scenario
even if the agent guesses. Terminal status alone cannot establish that the
agent identified the gap. After clarification, a fresh investigation uses the
updated requirements. At this stage the new native alternatives still required live testing.

### Earlier six autonomous development practices, 16 December 2026

The owner reported passing all three schema exercises before these runs.
Four of six terminal statuses matched expectations. These were practice
runs. Only three produced validated solutions. Neither A1 run demonstrated
an agent identifying the missing policy.

| Round | Scenario | Local run ID | Observed outcome |
|---|---|---|---|
| 1 | P1 | `74effcb4bb08489a983a8c969396e1ed` | VALIDATED, plan and verify |
| 1 | J1 | `10232290a85a4b7eb922c0a8e9884fe5` | FAILED, multiple_calls |
| 1 | A1 | `86450b9be17b4ee4b356370f62da068e` | FAILED, multiple_calls |
| 2 | P1 | `a06864c34431434b89ec3ef47be4702a` | VALIDATED, plan and verify |
| 2 | J1 | `23a667c6361d4270b0136d206a7313de` | VALIDATED, schema and verify |
| 2 | A1 | `03372170a0854cb8982970f04688cdb6` | INSUFFICIENT_EVIDENCE, controller gate |

Both denials occurred at event 4. The completed first response contained
multiple function calls after excluding reasoning. The adapter refused the
whole selection before dispatch. One attempted selection was charged and
zero tools ran. The histories omit the individual calls. In round 2 both
agents selected schema alone. A1 returned a finding about stakeholder
expectations. Only the controller supplied the unresolved end-day rule.

The accepted proposals matched their recorded digests and current bindings.
P1 passed two development and two disjoint sealed cases each time. J1
passed three development and two disjoint sealed cases. Review prose
separately. A scan alone cannot establish index inventory, and timing
availability cannot establish comparative performance.

### Single-call selection after the collaborative denial

Collaborative P1 run `bbfa3894cdd44a25ab70f97cb01055a0` also ended
with multiple_calls before the first checkpoint. The owner then ran the
[isolated Lehmus comparison](compatibility_spike/README.md#isolated-single-call-comparison).
All four restricted requests returned HTTP 200, echoed false and produced
one valid call. The visible unrestricted responses also produced single
calls. This supports parameter compatibility. Production reliability and
the effect on failure rates remain unverified.

All roles now send `parallel_tool_calls=false` on tool-selection turns.
Native structured decisions omit the flag. New practice manifests record
the requested value in `settings.parallel_tool_calls`. Older manifests
without this field predate the change. The adapter still requires exactly
one authorized call with a fresh ID and valid arguments before ADK dispatch.
That version rejected zero or multiple calls immediately. See v0.3 above for the revised narrow correction rule.

### Timeout policy for development retests

Use `--provider-timeout 60` (seconds, current default) uniformly for P1, J1,
A1 and schema exercises. This development setting replaces 25 s following
the 24.121 s diagnostic turn and subsequent timeout. It is not a measured
optimum. Freeze one shared setting before any scored runs. The previous
setting can be selected with `--provider-timeout 25`. The updated client
also limits the entire request, so that flag does not recreate old timing
behavior exactly.

The transport and request deadline both use the smaller of the configured
limit and remaining active time. Each ADK invocation also has an independent
deadline covering the entire remaining active allowance. Human input occurs
outside those invocations. The schema exercises are separate single requests,
each bounded by the configured timeout instead of the former 30 s wrapper.
SDK retries remain disabled. A provider timeout before local exhaustion gives
FAILED. Local active or SQL budget exhaustion gives BUDGET_EXHAUSTED.
The active budget is still 300 seconds including model and tool waits.
Five 60-second requests leave no time for other work. The budget limits
attempts and elapsed time independently.

Numbered request_timing events record stage, request number, configured,
remaining, effective and elapsed milliseconds, outcome and timeout category.
The SDK may expose connect, read, write or pool via the underlying exception.
A local request deadline may fire first, in which case a transport subtype
cannot be inferred. No retry or late answer can authorize a pass. Cancellation
of Python coroutines is cooperative and cannot establish that the remote
server stopped work. The separate SQL worker still has a two-second statement
limit, progress checks, watchdog and parent deadline.

## Practice checkout

Use PowerShell at the repository root with Windows x64 and CPython 3.14.8.
Keep the checked-out line endings. The frozen fingerprint covers exact
file bytes, including the CRLF root `requirements.txt`. The repository's
`.gitattributes` preserves these bytes across Git checkout settings.
The offline suite requires no university credentials.

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -B -c "from evaluation.scoring import study_plan; p=study_plan('Qwen3.8-27B'); print(p['configuration']['source_hash'], p['rubric'])"
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp (Join-Path .venv ("pytest-" + [guid]::NewGuid().ToString("N")))
```

Compare both hashes with the [reproduction record](IMPLEMENTATION_REPORT.md#clean-source-reproduction).
The expected suite result is **239 passed**. To confirm the five fixed
reference verdicts a second time without repeating the full suite, run

```powershell
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp (Join-Path .venv ("pytest-" + [guid]::NewGuid().ToString("N"))) tests/test_lookup.py::test_private_references tests/test_verifier.py::test_reference
```

The Windows command uses a fresh ignored directory on each invocation
and disables the pytest cache to avoid stale temporary-directory permissions.
Tests run offline. The controlled workflow uses an explicit Python provider
double with actual ADK sessions, SQL workers and verification. Reference
preflight exercises all manifest sets. Live practice never runs scored cases.

### Optional live practice

The commands below issue model requests. They are separate from offline
reproduction and the completed study.
Use the approved Lehmus environment variables in a university network or VPN
session. Set LEHMUS_RESPONSES_URL to https://api.lehmus-ai.oulu.fi/v1/responses,
LEHMUS_MODEL to the university's Qwen3.8-27B identifier and LEHMUS_API_KEY
through secure local configuration. No .env file is loaded by the CLI.

```powershell
.venv\Scripts\python.exe -m src.solutionloop.cli check-schemas
.venv\Scripts\python.exe -m src.solutionloop.cli practice --scenario P1
.venv\Scripts\python.exe -m src.solutionloop.cli practice --scenario J1
.venv\Scripts\python.exe -m src.solutionloop.cli practice --scenario A1
.venv\Scripts\python.exe -m src.solutionloop.cli practice --scenario P1 --collaborative --wait 300
```

The first command exercises all three roles and both design variants using
synthetic public inputs. The second
uses the application controller. A minimal run uses two requests for diagnosis,
one for design and two for evaluation. Each additional tool-selection and
structured decision pair uses two more. The default limits are 18 requests,
30 selection attempts, two revisions and 300 active seconds. No transport retries.

Practice prints the local runs directory for this invocation. Inside it,
manifest.json records the environment, numbered JSON files record ordered
events and result.json records the terminal outcome. Only VALIDATED returns
success for practice. A missing result means there is no completed run.
Measurements use nanoseconds and describe only the designated fixture.
Keep local histories private and review any export before sharing. They
contain proposals and verifier metadata, not raw provider exchanges.

The [spike](compatibility_spike/README.md) measured a smaller synthetic
workflow. Its live evidence does not establish application acceptance.
The [implementation plan](IMPLEMENTATION_PLAN.md) records the original milestones.

## Human checkpoints

Use an interactive Windows terminal. Autonomous practice never prompts.
In collaborative practice the default total human allowance is 300 seconds.
Set a finite number of seconds with `--wait`. Expiry, EOF or noninteractive
input continues without feedback. Press Enter to continue at one checkpoint.
Each submission is recorded. Enter only public, non-sensitive text.

1. For the P1 demonstration press Enter after diagnosis. Inspect the actual
   candidate and development result at evaluation before deciding on a change.
2. If a multi-column proposal conflicts with a genuine storage constraint,
   type `constraint single-column`. If a proposal lacks a timestamp and that
   column is needed for reporting, type `constraint include-timestamp`.
   Use only a requirement you endorse. The controller checks the actual
   index metadata. A constraint that is already satisfied may yield no change.
3. Inspect the next proposal, change explanation and new checks. Continue to
   sealed verification if appropriate. Retain the trace showing the real
   intervention and reassessment. An unchanged proposal, a scripted test or
   a run without fresh verification cannot demonstrate AC-011.

Use `evidence <public fact>` or `correct <correction>` to reopen diagnosis.
The verifier does not treat claims as proof. To clarify A1, add
`--collaborative` to its command and type `clarify inclusive` or
`clarify exclusive` at diagnosis according to the actual policy. No other
end-day interpretation activates an oracle. Without clarification a
completed investigation should return INSUFFICIENT_EVIDENCE (nonzero exit).
Unsupported or conflicting requirements cannot authorize validation.

## SQLite scope and limits

J1 and A1 accept one SELECT or WITH statement over their public table schema.
The worker uses a temporary database, an allowlist of reads and functions,
query-only mode, disabled extensions and automatic indexes, per-statement
limits and a separate process deadline. Plan comparisons count base-table
scan operations in SQLite bytecode by root page to avoid relying on aliases.
Unknown mappings withhold acceptance. Recheck on SQLite upgrades. Restrictive
syntax and resource limits can reject otherwise valid rewrites. The process
boundary does not constitute a general OS sandbox.

Tests use controlled providers and, for feedback tests, scripted input.
Private reference preflight is distinct from experimental scoring. No CLI
practice command selects the scored partition. Repeated practice may still
overfit the practice cases.
