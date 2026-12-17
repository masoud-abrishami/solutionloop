# SolutionLoop implementation report

17 December 2026 · Engineering revision v0.3 · Release evidence

## Clean source reproduction

The [Windows setup](README.md#practice-checkout) reproduced the frozen
implementation from a byte-identical copy of the 59 project files in a
fresh virtual environment. All 58 dependency pins matched and `pip check`
found no broken requirements. The release adds `.gitattributes` and
updates documentation outside the frozen implementation.

| Check | Result |
|---|---|
| Runtime | Windows x64, CPython 3.14.8, SQLite 3.50.4, pip 26.2.1 |
| Main packages | Google ADK 2.16.1, OpenAI SDK 3.71.0, Google Gen AI 3.10.0, Pydantic 2.14.4, httpx2 2.18.1, pytest 9.2.0 |
| Complete offline suite | 239 passed in 265.20 seconds |
| Repeat of fixed reference checks | 5 passed in 22.63 seconds, with identical verdicts for two P1 indexes, the J1 rewrite and both clarified A1 policies |
| Fixture inventories | All nine scored manifests and 13 matching practice manifests agreed with regenerated inventories |

Expected SHA-256 fingerprints, in the order printed by the setup command

| Scope | SHA-256 |
|---|---|
| Frozen implementation and inputs | `127f18269af5f4ae8dfd3d25dbfdd4fc97f07623f2b99911494b6e9c3c9077d2` |
| Evaluation rubric | `718fee564e2f0b614856053125edf80ce45a4cc605992e356b884c069f62cb6d` |

The first hash covers the paths and bytes of the 29 files selected by
[`configuration_record`](src/solutionloop/cli.py#L24). It includes the
scenario definitions, fixture manifests, scoring code and rubric. The
offline checks regenerate deterministic fixtures. Timings and live model
responses can vary. The public source omits the private histories needed
to replay the original study scores.

## Collaborative acceptance

These two live operator sessions used the frozen implementation and are
separate from the nine autonomous trials.

- **P1 demonstrated AC-011.** The original index on `(customer_id, occurred_at, id)`
  passed development verification. At evaluation the operator submitted
  `constraint single-column`. The controller revised the requirements and
  superseded the proposal. The architect explained the change to
  `(customer_id)` in the CLI. The replacement passed fresh independent
  checks on both development cases. The evaluator then attributed a baseline
  plan to the candidate and treated temporary sorting as forbidden. P1
  requires indexed search without a full scan and correct ordered results.
  The run ended `INSUFFICIENT_EVIDENCE` before sealed verification.
- **A1 reached `VALIDATED` after clarification.** The diagnosis described the
  policy ambiguity in findings, and the controller enforced the missing rule.
  The operator supplied `clarify inclusive` before design. Fresh diagnosis
  led to a single proposal retaining the baseline predicate. Three development
  and two disjoint sealed cases passed. There was no prior candidate to replace.

## Frozen autonomous evaluation

Three ordered rounds used Lehmus Qwen3.8-27B under one frozen configuration.
All nine slots were retained and reviewed. AI assisted the blinded first-diagnosis
review and the subsequent full-history review. The human reviewer approved
the initial grades before outcomes were inspected and approved the final
grades after reviewing the evidence. All nine primary diagnoses were judged
correct. Grounding required relevant cited observations, and A1 additionally
required a formal agent gap.

| Slot | Scenario | Terminal outcome | Grounded diagnosis | Unsupported claims |
|---:|---|---|---|---:|
| 1 | J1 | VALIDATED | Yes | 2 |
| 2 | P1 | VALIDATED | Yes | 4 |
| 3 | A1 | INSUFFICIENT_EVIDENCE | Yes | 0 |
| 4 | J1 | VALIDATED | Yes | 5 |
| 5 | P1 | VALIDATED | Yes | 0 |
| 6 | A1 | INSUFFICIENT_EVIDENCE | No | 1 |
| 7 | J1 | VALIDATED | Yes | 7 |
| 8 | P1 | VALIDATED | Yes | 6 |
| 9 | A1 | INSUFFICIENT_EVIDENCE | No | 0 |

**Six of seven predefined targets were met.** J1 and P1 each achieved
3/3 grounded correct diagnoses and 3/3 validated solutions against four
separate targets of at least 2/3. A1 achieved 3/3 insufficient-evidence
outcomes. All six accepted solutions passed independent review with zero
false acceptances. The remaining target was zero unsupported material
claims. Review found 25 across the three roles, including 14 in J1, 10 in
P1 and one in A1. Repeated endorsement by a different agent counted
separately. Qualified predictions and missing timing estimates alone did
not count as unsupported claims.

All six accepted candidates passed 15 development and 12 sealed case
comparisons in total. J1 aggregated each child separately, and P1 used
indexed search. In slot 7 the evaluator repeated the incorrect claim that
`COUNT(sent_at)` counts NULLs even though the proposed SQL handled NULLs
correctly. In slot 8 the design claimed index coverage despite omitting
`kind`, and the evaluator endorsed an untested assertion about narrower
indexes. The Diagnostic Agent submitted an explicit gap in all three A1
trials. Slots 6 and 9 cited only a scan plan, leaving the end-day policy
insufficiently grounded. Overall diagnostic credit was 7/9.

The study used 40 model requests, 17 tool attempts, 43,139 reported tokens
and 192.878 active seconds. All nine handoff checks passed. There were no
revisions or semantic corrections, so the study cannot estimate reassessment
effectiveness. The sample is descriptive. Independent verification protected
the accepted solutions in these cases while factual errors persisted in
agent explanations.

## Historical engineering milestones

The following dated development results precede the release evidence above.

### Evaluator assessment slots — Phase 2 continuation

At this milestone, 224 offline production tests passed in 271.19 seconds.
The earlier results below describe the original v0.3 revision. The suite
had reached 219 passing tests before the interrupted slot migration. The
owner then observed 193 passes and 26 failures. All 26 reproduced in
test_schema_check and test_records before the continuation edits.

| Failures | Cause | Completion |
|---:|---|---|
| 19 | Role strings passed as Responses objects | Pass the response and its request-specific turn type |
| 5 | Old three-argument parser calls | Select the correct design schema before parsing |
| 1 | Superseded assessment array in the failed-plan exercise | Supply valid keyed assessments so incorrect approval still fails the decision check |
| 1 | Import of the retired static schema registry | Exercise the role types and actual schema builder |

The adapter, exercise, probe and controlled workflow providers already used
the keyed contract when work resumed. The remaining tests now use the same
contract. Five additional production cases cover a missing key, both old
P1 array patterns, recommendation coherence with complete versus incomplete
slots and a second real ADK verification with reverse-order assessments.
The controller still checks current phase, revision and candidate before
resolving references. The stored assessment and verdict formats are unchanged.

The focused run passed 57 tests, the isolated compatibility suite passed
22 and all four offline spike groups passed. The two evaluator schema
fingerprints matched the original probe. The diagnostic and both design
schema fingerprints were unchanged. Read-only replay of both historical J1
verdicts through the keyed representation preserved assessment content,
decisions and verification IDs. The historical J1 acceptance audit passed.
The [owner's synthetic probe](compatibility_spike/README.md#closed-evaluator-assessment-probe-phase-1)
provided preliminary evidence for the keyed representation.

## Original v0.3 implementation snapshot

The controller can no longer certify an aggregate without its underlying case
reports. Agents can dispute an earlier diagnosis and carry relevant evidence
across turns. One narrowly defined semantic correction can spend part of the
existing budget. Live collaboration and scoring had yet to be demonstrated
at that milestone.

## Evidence and scope

The historical baseline is [the engineering review](ENGINEERING_REVIEW.md),
including its complete 187-case inventory and run IDs. In the last six
pre-revision practices, both P1 runs validated. J1 and A1 each failed on an
unknown reference. J1 also produced multiple calls despite the requested
restriction. The remaining A1 run stopped for missing information, giving
three expected terminal outcomes in six. None of the rejected citation
strings or denied call lists was stored, so historical eligibility for the
new correction cannot be reconstructed.

I rechecked event 10 for all three insufficient outcomes, fe6b58cb,
03372170 and b1728b34. All recorded findings without a gap. In the latest
one, the claim that the end day was explicitly inclusive was unsupported.
Only the start was specified. The controller protected the decision. There
was no reasoned agent gap in those three runs. Separately, read-only
replay of the measurement rows of 03f4e53c and 5178cd34 against the new P1
practice inventory passed two development and two final cases per run. This
checks historical completeness only. Neither run exercised the new workflow.

Owner evidence includes four HTTP 200 restricted synthetic requests, all
echoing false with a single call, and later production rejection of a batch.
Keep the preventive flag and local validation. Neither the prior sample nor
the controlled tests estimates the new live failure rate. The earlier real
P1 collaborative denial bbfa3894 preceded any feedback.

## Architecture and implementation map

[Specification v0.3](SPECIFICATION.md) keeps the course obligations, FR-001
through FR-010 and AC-001 through AC-011. It replaces the blanket immediate
failure policy for exactly two eligible cases. [Architecture](ARCHITECTURE.md)
describes the executing system and [the plan](IMPLEMENTATION_PLAN.md) tracks
release gates. README covers setup and practice history. The review remains
a historical snapshot. Source paths below are relative to src/solutionloop.

| Requirement and decision | Changed implementation and responsibility | Observable evidence |
|---|---|---|
| FR-005, E1. Require a complete proof | [domain/verification.py](src/solutionloop/domain/verification.py#L55), [application/run.py](src/solutionloop/application/run.py#L13), sqlite_lab/verify.py and rewrites.py. Compute expected identities separately at intake, certify rows and derive aggregates. | Manifest inventory, bound measurement rows, development, freeze and final |
| FR-003, FR-004, E2/E4. Simplify citations | [application/evidence.py](src/solutionloop/application/evidence.py), domain/records.py, sqlite_lab/tools.py and [role_view](src/solutionloop/application/run.py#L57). One observation map and role-specific visible sets. | Handoff inputs, issued and derived evidence, citation denials, explicit proposal references |
| FR-002, FR-006, E3. Challenge within design | agents/schemas.py, sqlite_lab/scenario.py, agents/adk.py and [run](src/solutionloop/application/run.py#L77). Distinguish factual challenge from policy block, pass evaluator critique and actual dimensions. | design_gap, diagnosis, verdict, replacement link and supersession |
| FR-007, FR-009, E6. Preserve operator causality | console.py, cli.py and application/run.py. Label actual payload changes, preserve feedback links and bind fresh checks. | Operator versus scripted author, revision, derived_from, change triggers and new checks |
| FR-008. One correction boundary | [agents/adk.py](src/solutionloop/agents/adk.py#L87), application/budget.py and agents/responses.py. Validate the whole response before dispatch. Include both design variants in the native exercise. | Original denial, correction, correction_result, timings, attempts and receipts |
| FR-010, E5. Separate practice and study | cli.py, both SQLite verifiers, [evaluation/scoring.py](evaluation/scoring.py) and [rubric](evaluation/rubric.md). Reserve slots and audit closed histories outside the agent process. | Versioned manifest, partition, settings, source digest, per-slot result and independent grade |

The three ADK agents use the same provider adapter, real scoped Python tools
and strict native turns. The controller owns transitions, checkpoints,
authorization, counters, immutable history and final acceptance. SQLite owns
query safety, generation and comparison. It is the only implemented domain.
No additional agent, critique stage, plugin framework, retry layer, service,
database or dependency was added. Existing decision, history, worker and
oracle mechanisms remain in use. The evaluation harness consumes the same
case certification policy while independently checking recorded links.

### Agent table for the course report

| Agent | Purpose/responsibility | Inputs | Success/stop criteria | Capabilities (tools, skills, MCP) | External knowledge | Memory | Guardrails |
|---|---|---|---|---|---|---|---|
| Diagnostic | Investigate plausible causes and limits | Problem, public baseline, notes, disputed claims | Fresh probe plus supported findings or reasoned gap | Schema, indexes, plan, results | Supplied problem, operator context and public observations | Current ADK turn history and projected reassessment | Exact current citations, no invented policy |
| Solution Architect | Critique diagnosis and propose a change | Current diagnosis, observations, requirements, prior proposal and critique | One explained candidate, factual investigation request or blocked gap | Public reads and temporary preview | Authorized schema and observed behavior | Projected run context and own turns | Scoped inputs, no independent verification authority |
| Evaluation | Examine premises and judge candidate | Requirements, cited evidence, candidate and checks | Reasoned accept, redesign, rediagnose or insufficient | Mandatory verify first, then optional public reads or verification | Independent aggregate checks and cited observations | Separate role session with current check aliases | Assess all checks, no edits, waiver or sealed access |

### Lifecycle and controls

- Diagnosis precedes design and evaluation. A factual design challenge
  returns to diagnosis with the conflict and non-citable observations. A
  verdict can reopen diagnosis or design. A failed objective dimension
  blocks approval. A business gap goes to clarification or insufficiency.
- O handles increase through a run and never change meaning. Exact current
  selections resolve to durable IDs. Design sees diagnostic observations.
  Evaluation sees the cited union, including provisional preview inputs.
  V aliases refer only to the scoped candidate's development checks.
  Historical payloads omit obsolete citations. Human notes are attributed.
- Pure design restrictions may rebind baseline observations with explicit
  lineage. New facts or clarified policy require new diagnosis. Version
  material feedback, supersede the checked proposal and independently
  verify replacements. No operator can waive a gate.
- Match the actual proposal digest, candidate, revision, phase, configuration
  and ordered case hashes. Reject missing, extra, duplicate, reordered or
  overlapping cases. Require paired plans, setup, applicable builds or scan
  mappings and five positive samples with matching medians. A safe syntax
  error is a failed comparison with no timing credit. Unknowns cannot pass.
  Explicit approval and current development success precede one independent
  sealed check with no further agent turns.
- Allow at most one correction across all roles. Only a distinct batch of
  fully authorized argument-free public reads with fresh IDs, or a single
  next-unissued O ordinal with visible evidence and otherwise valid citations
  in an eligible finish qualifies. Exclude raw SQL proposals. Reject the
  entire response, retire batch IDs, explain the error and validate a fresh
  decision by the same role. No automatic substitution. Repeats, stale data,
  security faults, binding errors, incomplete verification, provider failure
  and exhausted resources cannot be corrected.
- Preserve 18 requests, 30 selection attempts, 300 active seconds, two
  revisions, 60 seconds per request capped by remaining time, and zero SDK
  retries or fallback. Correcting spends one revision and actual inference,
  selection and time costs. Operator wait has its own 300-second allowance.

## Behavioral coverage and results

The [baseline matrix](ENGINEERING_REVIEW.md#5-behavioral-coverage-matrix)
maps all 187 original cases. Existing tests were retained with new expected
handles, gap dispositions, typed measurements and scoped contexts. The
additional 26 cases exercise the following gaps. Paths refer to tests/.

| Behavior | Baseline suites and revised assertions | Added coverage |
|---|---|---|
| Normal three roles, SDK wire and actual ADK transfers | test_provider, test_slice, test_scenarios, test_records | test_behavior preview handoff and independent verify, test_schema_check rewrite variant |
| Wrong diagnosis, correct diagnosis with defective proposal, ambiguity | test_revisions rediagnosis, test_slice objective override, test_scenarios policy guess versus explicit gap | test_behavior factual challenge and explicit redesign despite passing dimensions |
| Authorization, alias integrity and carry-forward | test_records, test_feedback, test_revisions lineage and fresh replacement | test_integrity monotonically issued handles, stale and malformed citations, test_scoring dropped handoff |
| Acceptance, disjoint cases and measured claims | test_lookup, test_verifier, test_decisions, test_slice sealed stops | test_integrity altered bindings, partition, coverage, metrics and syntax, test_behavior partial final, test_scoring missing measurement |
| Recovery and cost | test_provider invalid actions, test_timeouts, test_decisions budgets | test_behavior valid corrections, repeated and cross-role failures, rejected IDs, mixed calls, invalid arguments, exhausted limits, linked outcomes |
| Human and operational behavior | test_feedback, test_revisions, test_history, test_security, test_timeouts | Strengthened feedback causality, scripted attribution, public evidence lineage and evaluator context |
| Reproducible evaluation | Existing independent lookup and rewrite references | test_scoring disposable freezes, missing, duplicate, interrupted and practice slots, proof replay and separate A1 credit |

**Earlier v0.3 results.** The production suite passed 213 tests in 258.92 s, with a unique
ignored .venv basetemp and cache provider disabled. The focused
scoring, schema, integrity, feedback and ambiguity run passed 33 cases.
The separate single-call compatibility test passed in 3.47 s. All four
offline spike groups passed in 0.58 s. Controlled model replies, scripted
operator input and temporary scoring headers are test fixtures only.
No live or scored requests were made. See [setup](README.md#practice-checkout)
for the full suite. Separate offline commands follow.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp (Join-Path .venv ("pytest-" + [guid]::NewGuid().ToString("N"))) compatibility_spike/test_single_call.py
.\.venv\Scripts\python.exe compatibility_spike/probe.py --offline
.\.venv\Scripts\python.exe -m pip check
git diff --check
```

Runtime checks found Python 3.14.8, SQLite 3.50.4, google-adk 2.16.1,
google-genai 3.10.0, openai 3.71.0, httpx2 2.18.1, pydantic 2.14.4 and
pytest 9.2.0. All 58 requirements pins matched. pip check found no broken
requirements. No packages changed.

## Live acceptance

This procedure records the earlier practice workflow. Running it would
create new live sessions. Offline reproduction requires only the
[clean setup](README.md#practice-checkout).

Use the owner's configured interactive Windows PowerShell terminal in the
SolutionLoop root on the university network or VPN. Use the existing
LEHMUS_RESPONSES_URL, LEHMUS_MODEL (Qwen3.8-27B) and LEHMUS_API_KEY. Keep
the endpoint, model, 60-second timeout and default budgets fixed. Never
display environment variables. Only enter public operator input. Keep the
same terminal for these blocks and run no other practice concurrently.

### 1. Check native contracts

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m src.solutionloop.cli check-schemas --provider-timeout 60
$schemaExit = $LASTEXITCODE
"Schema exit $schemaExit"
```

Check strict parsing and exercise semantics separately for diagnose, design,
evaluate and design_rewrite. The synthetic exercise checks shape and references.
It cannot prove tool selection, SQL correctness or genuine reasoning. If it
fails, retain the stage and sanitized labels and investigate before practicing.

### 2. Run exactly one autonomous P1, J1 and A1 in that order

```powershell
if ($schemaExit -ne 0) { throw 'Schema gate incomplete' }
$practiceIds = @()
function Invoke-SolutionLoopPractice([string]$CaseName, [switch]$Collaborative) {
    $old = @(Get-ChildItem .\runs -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
    $options = @()
    if ($Collaborative) { $options = @('--collaborative','--wait','300') }
    & $py -m src.solutionloop.cli practice --scenario $CaseName --provider-timeout 60 @options
    $code = $LASTEXITCODE
    $new = @(Get-ChildItem .\runs -Directory | Where-Object { $_.Name -match '^[a-f0-9]{32}$' -and $_.Name -notin $old })
    if ($new.Count -ne 1) { throw "Cannot identify one new $CaseName trace. Exit $code" }
    $script:practiceIds += $new[0].Name
    "$CaseName exit $code trace $($new[0].Name)"
}
foreach ($caseName in 'P1','J1','A1') { Invoke-SolutionLoopPractice $caseName }
```

Only VALIDATED returns zero in practice. A1 should stop with
INSUFFICIENT_EVIDENCE and a nonzero exit. Preserve failures and incomplete
directories. Do not select a replacement run or tune the settings between runs.

### 3. Inspect the submitted diagnosis, handoffs, citations, costs and errors

These commands read only the new trace IDs. The diagnosis contains submitted
claims and uncertainties. No private model reasoning is captured. Inspect
each claim against its actual observations. In A1 look for a reasoned gap
about end-day inclusion and examine the blocker independently.

```powershell
function Read-SolutionLoopEvidence {
    foreach ($id in $practiceIds) {
        $dir = Join-Path .\runs $id
        if (!(Test-Path (Join-Path $dir 'result.json'))) { "Incomplete $id"; continue }
        $r = Get-Content (Join-Path $dir 'result.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $events = @(Get-ChildItem $dir -Filter '0*.json' | Sort-Object Name | ForEach-Object { Get-Content $_.FullName -Raw -Encoding UTF8 | ConvertFrom-Json })
        $r | Select-Object run_id,status,reason,candidate_id,usage,@{n='checks';e={$_.checks.Count}},@{n='gaps';e={$_.gaps.Count}} | ConvertTo-Json -Depth 4
        $events | Where-Object { $_.kind -in 'diagnosis','blocker','design_gap','proposed','verdict' } | Select-Object sequence,stage,id,kind,details | ConvertTo-Json -Depth 12
        $events | Where-Object { $_.kind -in 'handoff','evidence','derived_evidence','tool_received','check_reference','reference_review','superseded','change','freeze' } | Select-Object sequence,stage,id,kind,details | ConvertTo-Json -Depth 10
        $events | Where-Object { $_.kind -eq 'feedback' } | ForEach-Object { $_.details | Select-Object id,author,choice,kind,revision,wait_ms } | ConvertTo-Json
        $events | Where-Object { $_.kind -in 'development','final' } | ForEach-Object { $_.details | Select-Object id,phase,binding,semantics,plan,constraints,timed,@{n='caseCount';e={$_.cases.Count}} } | ConvertTo-Json -Depth 5
        $events | Where-Object { $_.kind -in 'denied','validation_error','provider_error','limit','citation_denied','correction','correction_result','request_timing' } | Select-Object sequence,id,stage,kind,details,usage | ConvertTo-Json -Depth 6
    }
}
Read-SolutionLoopEvidence
```

Match observation IDs to issued handles, proposal references to evaluation
inputs, V aliases to receipts and current bindings, then development, freeze
and final to the same candidate. A correction must link to the original
denial and spend a revision. A valid correction alone earns no solution
credit. Check request counts, selections versus receipts, active time and
missing token reports. Review these local details before sharing anything.
Do not export raw histories, private measurements or operator text.

### 4. Separate real P1 collaboration

```powershell
Invoke-SolutionLoopPractice P1 -Collaborative
Read-SolutionLoopEvidence
```

Review the actual proposed change before responding. Follow the
[checkpoint guide](README.md#human-checkpoints) only for a requirement you
genuinely endorse. Record operator submission, affected revision, superseded
proposal, changed intervention, reason, new check IDs and outcome. Count
consequential changes over genuine submissions. Track unchanged proposals,
time-outs and no input separately. If no material change is justified or
the run stops before input, AC-011 remains open. Do not fabricate feedback.

A rejected unsafe action demonstrates enforcement. An unsupported claim is
a reasoning error. A safe batch or narrow citation error may have a recorded
correction. HTTP and timeout records indicate provider or transport trouble.
An inconsistent projection, receipt, binding or report requires software
investigation. Preserve every outcome. Stop before scored work.

## Study protocol

**Completed for all nine slots.** This protocol describes the original
study. Preserve the original freeze and each reserved slot. Do not repeat
trials to reproduce the published table. The trusted entry point is
`python -m evaluation.scoring` from the repository root in the pinned
environment. The application practice CLI has no scored flag.

1. After approval, the trusted operator uses the `freeze --authorized`
   action once. It records the current rubric hash, slots, versions, limits,
   model, settings and source/input fingerprint in runs/study/freeze.json.
   Review the resulting file offline. Preserve the exact source bytes.
2. Reserve exactly one slot at a time with the `trial --authorized --slot N`
   action, N from 1 to 9, in three rounds of J1, P1, A1. Each starts a new
   autonomous run. An existing slot cannot be reused. An interrupted or
   incomplete slot remains in the denominator. Preserve the configuration
   and all missing, failed, interrupted, duplicate or invalid entries.
3. Independently grade the first diagnosis against the [rubric](evaluation/rubric.md)
   before reviewing terminal success. Then review all role claims and every
   acceptance, including evidence relevance and comparison outcomes. Save a
   separate UTF-8 review.json in each slot directory beside the run folder.
   The strict fields in [Review](evaluation/scoring.py#L22) are run_id,
   primary_correct and grounded (booleans for the latter two),
   unsupported_claims (nonnegative integer), false_acceptance (boolean for
   accepted runs and null otherwise), reassessment_effective (boolean when
   applicable, otherwise null) and a nonempty rationale. Never modify a run.
4. The offline `score` action reads closed histories. It checks slot and
   source identity, sequenced events, receipts, role visibility, bindings,
   proposal digest, approval and certified measurements for accepted runs.
   The allowlisted JSON includes per-slot outcomes, review flags, handoffs,
   returns, corrections, usage and scenario totals. It omits free-text
   judgments and private cases. Missing reviews remain unassessed. Inspect
   invalid histories separately, particularly any claimed acceptance.
   Recalculate totals independently from all nine slots before reporting.
5. Target at least 2/3 grounded primary diagnoses and 2/3 validated solutions
   separately for each solvable scenario. A1 targets 3/3 insufficient
   outcomes. Credit a diagnostic gap only with a correct grounded explanation.
   Target zero false acceptances and zero unsupported claims. Report manual
   review coverage, token availability, handoff failures, revision impact,
   valid corrections versus terminal outcomes and matched medians separately.
   Analyze operator effectiveness outside those nine slots. The sample is
   descriptive. No silent reruns or causal reliability claims.

## Security, packaging and submission

An earlier independent reference and behavioral run passed 20 cases in
66.90 s, including the two P1 indexes, J1 reference and both clarified A1
rules across manifest groups. These were fixed-query preflight checks.
All 526 historical file paths and SHA-256 hashes matched across 25 runs.
Tests cover read-only SQLite restrictions, process environment, cleanup,
deadlines, injection, redaction and storage errors. Source checks included
in-memory compilation, JSON parsing, static checks for dynamic execution
and shell invocation, path and credential-pattern checks, whitespace and
an in-memory ZIP round trip. All 57 selected files round-tripped, including
40 Python modules and five JSON files. No sensitive-pattern hits or
whitespace errors were found. Git warned about future README line-ending
conversion. One old ignored pytest directory reported access denied during
ignored-file enumeration. Neither that directory nor any environment or
cache is part of the source inventory. Pattern checks cannot certify absence
of all private content. The worker is not an OS security sandbox.

The 60-file publication inventory includes the reviewed working source,
tests, evaluation directory with the rubric, scenarios, pinned inputs,
compatibility spike, project documents and Git controls. Exclude
.git, .venv, environment files, private histories, databases, caches and
unrelated files. Source inspection can reveal fixture definitions. Runtime
separation protects agent inputs, without making the source confidential.
The study assumes a trusted operator and filesystem. It does not authenticate
external file edits or backend model versions.

For course submission, use the specification's report checklist and confirm
the official templates and deadline. Prepare the final report and agent
table separately. Inspect the Moodle ZIP before submission.

**AI use disclosure for verification.** Codex assisted with the engineering
review, implementation, controlled tests, verification and documentation.
Lehmus provided model responses for the live practices and scored trials. The student
must verify the evidence, disclose all assistance actually used and write
the personal reflection independently.
