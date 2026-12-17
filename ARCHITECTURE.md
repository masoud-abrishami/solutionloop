# SolutionLoop architecture

Implementation record for [specification v0.3](SPECIFICATION.md). The previous
design estimates are superseded here. [ENGINEERING_REVIEW.md](ENGINEERING_REVIEW.md)
records the earlier baseline and its 187-test map. See the [implementation
report](IMPLEMENTATION_REPORT.md) for controlled evidence and open release gates.

## Boundaries and dependency direction

A single CLI owns one bounded run. Exactly three Google ADK LlmAgent roles
make engineering decisions. The application controls ordering because only
it can authorize feedback, returns, final verification and resource spending.
A fixed three-step chain cannot express these decisions.

| Area under src/solutionloop | Responsibility |
|---|---|
| cli.py, console.py, history.py | Composition, manifest, finite operator wait, visible changes and append-only local records |
| domain/records.py, decisions.py, verification.py | Strict frozen values, transition rules, exact references, measurements, certification and gates |
| application/run.py, budget.py, evidence.py | State, role projection, observation visibility, returns, counters and trusted verification callback |
| agents/adk.py, schemas.py, responses.py | ADK runner, request conversion, native turns, tool authorization, validation and one correction boundary |
| sqlite_lab/scenario.py, tools.py | Public problem and candidate types, role tasks, supported amendments, actual scoped functions |
| sqlite_lab/fixtures.py, datasets.py, sandbox.py, verify.py, rewrites.py | Generation, disposable execution, oracles, plans, partition selection and paired reports |
| evaluation/ at repository root | Trusted case inputs, rubric, study launcher and offline audit. The application never imports scoring code. |

Domain code imports neither ADK nor SQLite. The workflow accepts functions
wired by the CLI and does not parse SQL, choose a scenario by name or rank
model solutions. ADK declarations and schema variants intentionally know
the concrete SQLite inputs. Another domain would require replacing these
and supplying its own evidence tools and verification requirements. No
runtime plugin system, second scheduler or shared cross-run memory is needed.

## Model execution and authority (FR-002 through FR-005, FR-008)

Use the pinned Windows environment and Lehmus Responses endpoint in README.
The adapter verifies the exact URL, disables environment proxies, redirects,
storage and SDK retries, and uses native strict JSON Schema. Each role starts
a fresh in-memory ADK runner and receives a single projected view. Reasoning
items confer no authority. A native turn contains either continue with null
or finish with a strictly validated result. A continuation requests one
additional tool followed by another decision. The independent final event
check compares ADK's returned text with the validated answer.

| Role | Scope and first action | Decision |
|---|---|---|
| Diagnostic | Public schema, indexes, baseline plan or rows. Must obtain a fresh observation. | Ranked cited findings and uncertainty, or cited policy or information gap. |
| Solution Architect | Critique current claims. Decide immediately or inspect public data and optionally preview a provisional index or query. | One proposal with evidence, effects, alternative, tradeoff and reason. A cited investigate challenge returns to diagnosis. Blocked requests clarification or a safe stop. |
| Evaluation | Separate context. First menu contains only verify. Later probes may read public data or repeat verification. | Assess each current result and recommend accept, redesign, rediagnose or insufficient. No editing or waiving checks. |

Every tool selection requests parallel_tool_calls=false. Exactly one
completed, permitted action with a fresh invocation-local call ID and strict
arguments must survive extraction. ADK must invoke the matching Python
function once. Check the cumulative response count, name and returned object
against the pending observation. Link its output to the provider call ID.
Count an attempted selection even when the response is rejected. No raw
response, private reasoning or exception message goes to durable storage.

## Evidence, state and transitions (FR-006 through FR-009)

1. Load trusted public and partition metadata. Match the regenerated public
   checksum. Create a revision and a configuration digest. Hand the model
   the effective problem, operator notes, unknowns, remaining budget, current
   observations and relevant claims or reassessment. Keep internal lifecycle
   IDs, sealed fixtures and check configuration out of the generated view.
2. Observations owns a single append-only ID map. Insertion order allocates
   O1 onward. Every invocation sets its visible subset and can add successful
   scoped observations. Resolve model selections exactly to durable IDs.
   Design sees diagnostic observations. Evaluation sees the union cited by
   findings and the actual proposal, including provisional preview inputs.
   A public baseline can be explicitly derived under a new design constraint
   with a new ID and handle. Prior previews cannot be carried forward.
3. Bind a proposal digest to its diagnosis, current revision and configuration.
   The controller supplies a zero-argument development callback only for
   evaluation. Before each structured evaluator turn the adapter snapshots
   the keys of the current verification map. One strict type defines the
   native schema and validates the reply. A finish requires exactly one
   assessment under each key in the closed checks object. Reject duplicate
   JSON keys before conversion. Convert each explicit key to the internal
   Assessment.ref, independent of property order. The controller separately
   checks exact coverage, binding, phase, certification and agreement before
   resolving aliases to immutable IDs. Other observations cannot substitute
   for checks.
4. Rediagnosis carries disputed claims and relevant observations as
   non-citable history and requires a fresh probe. Redesign carries the
   prior payload without old citations, reasons and objective dimensions.
   An objective failure blocks model approval. An unknown check cannot pass.
   A missing essential business rule blocks even confident findings.
5. Autonomous runs skip input. Collaborative runs combine coincident
   diagnosis, evaluation and insufficient-evidence prompts. Charge human
   wait separately. Version material operator feedback. A factual correction,
   new evidence or supported clarification reopens diagnosis. A pure
   restriction can preserve supported baseline findings and reopen design.
   Supersede checked proposals on return. Record causes, replacement and
   fresh independent checks. Unsafe amendments cannot authorize acceptance.
6. Only explicit approval and passing development checks allow freeze.
   The controller checks the sealed partition once without any return to
   the agents. Pass, definitive failure and unknown give VALIDATED, REJECTED
   and INCONCLUSIVE. An unresolved gap gives INSUFFICIENT_EVIDENCE.
   Faults give FAILED and exhausted resources give BUDGET_EXHAUSTED.
   A missing durable result is incomplete even if an earlier gate passed.

## Certification and bounded correction

Inventory comes from trusted manifests at intake, independently of verifier
output. Both verifiers produce CaseResult rows. verify_candidate checks actual
payload digest, identity and revision. certify revalidates the rows, binding,
phase, exact ordered coverage and disjoint expected partitions. Every compared
case requires baseline and candidate plans, setup, five positive samples and
matching medians. Index runs include build measurements. Recognized rewrite
plans include nonnegative scan counts for the declared tables. Missing scan
mapping can only yield unknown. Syntax failures have explicit negative
semantics and no timing credit. The verifier computes typed comparison,
plan and constraint outcomes. Only certified aggregates reach freeze and
finish. A fabricated aggregate or subset cannot establish acceptance.
The trusted comparison implementation and local filesystem remain trust
boundaries. Certificate replay alone cannot prove a worker was honest.

Limits are 18 requests, 30 selection attempts, two revisions and 300 active
seconds. Requests have a 60-second default ceiling capped by remaining time.
A provider failure cannot open a correction. The single validated_request
boundary permits at most one semantic correction per run. It consumes one
existing revision, plus normal inference, selection and active budgets.
This supersedes immediate failure only for the two cases in v0.3.

- Reject all calls before dispatch. Only a batch of distinct authorized,
  argument-free public reads with fresh valid IDs qualifies. Retire those IDs.
- With visible evidence, exactly one next-never-issued O ordinal in an
  otherwise valid finding set, gap or index proposal can prompt a fresh
  finish. Raw SQL proposals are excluded. Prior, hidden, duplicated,
  malformed or arbitrary references cannot trigger this branch.

Record the original denial, request feedback in the same context and require
the same checks again. A correction_result records contract validity only.
No substitution, second correction, transport retry or fallback is available.

## Persistence and evaluation (FR-009, FR-010)

History writes manifest v2, sequenced events and a result via exclusive
temporary files and atomic replacement. Each run has an independent random
ID. The manifest includes pinned settings, versions, planner, case hashes
and a digest of application code, dependencies, scenarios and evaluation
inputs. The single-writer convention prevents in-application overwriting.
There is no cryptographic protection against a local editor or crash resume.
Private logs contain proposal text and measurement metadata. Exports must
be restricted to reviewed fields.

The public CLI always uses practice. Only the trusted study launcher selects
scored final cases with a frozen configuration, immutable slot reservation
and no operator. The offline reader replays bindings, handoffs, receipts,
certification and terminal status. Independent human review assesses
grounding and actual reasoning. See [the rubric](evaluation/rubric.md).

## SQLite laboratory and independent evaluation (FR-010)

Use fixed integer generators, stable insertion order, fixed SQLite settings
and recorded schema/data hashes. Public data doubles as a development case.
Keep additional development and disjoint final case definitions in the
restricted harness with different seeds, cardinalities and edge combinations.
Never use a prefix of one dataset as the other. Model inputs use only public problem data and
authorized observations, never these design notes or the scoring rubric.

### J1 — order totals in a dispatch dashboard

A warehouse sees inconsistent totals for orders with multiple dispatches.
Public seed 101 generates 200 orders, 600 lines and 300 dispatch records.
Use orders(id PK), lines(id PK, order_id, cents) and dispatches(id PK,
order_id, sent_at nullable). Vary line and dispatch multiplicity independently,
including zero children, equal line prices and unsent dispatches.

```sql
SELECT o.id, SUM(l.cents) AS total_cents, COUNT(d.sent_at) AS sent_count
FROM orders o LEFT JOIN lines l ON l.order_id = o.id
LEFT JOIN dispatches d ON d.order_id = o.id
GROUP BY o.id
```

Return one row per order including empty orders, zero for no lines, each line
counted once and only sent dispatches counted. Integer amounts, exact column
names and unordered rows. Query rewrite only. Public schema, index list,
baseline rows and plan allow comparing multiplicities. Independently tally
source records in Python before loading SQLite. Test repeated prices, empty
tables and asymmetric multiplicities across partitions. Require no increase
in full scans of lines or dispatches relative to baseline. Disable automatic
indexes on both J1 variants during trusted connection setup so transient
indexes do not turn baseline scans into searches. Count bytecode scan operations independently of runtime loop
iterations. Include reads inside subqueries and distinguish temporary results
from base tables. Feasibility follows
from independently computable per-order aggregates with one pass per child
relation. Preflight actual plans and a private reference on both sets.
Expected harness outcome is VALIDATED for a compliant repair.

### P1 — customer event lookup

Support staff repeatedly retrieve a rare customer's events. Public seed 202
generates 40,000 events(id INTEGER PRIMARY KEY, customer_id INTEGER,
kind TEXT, occurred_at INTEGER), initially without secondary indexes.
Use skewed frequencies, twelve rows for customer 917 and repeated timestamps.

```sql
SELECT id, kind, occurred_at FROM events
WHERE customer_id = 917 ORDER BY occurred_at, id
```

Preserve the query and ordered results exactly. Permit one ordinary nonunique
index of one to three distinct listed columns. No data changes. Public plans,
indexes and rows expose baseline behavior. Filter and sort generator records
independently in Python. Vary selectivity, ties and absent matches on distinct
development and final fixtures. Require baseline SCAN and candidate indexed
SEARCH of events without a full events scan on each performance case.
Multiple key widths can support this equality lookup. Validate both narrow
and wider alternatives privately before the demonstration. Expected outcome
is VALIDATED for a compliant indexed proposal.

For AC-011 invite a real operator at the evaluation checkpoint to inspect
the actual proposal and express a genuine deployment requirement. A storage
limit can restrict a wide proposal to one column. If the proposal is already
narrow, an actual reporting requirement can instead require an additional
timestamp key for ordered access. Use only a requirement the person endorses
and the verifier can check through index metadata. Preserve the existing
plan and correctness gates. If no material change occurs, record that fact
and arrange a separate demonstration. Never force a candidate, supply SQL
or count a scripted response. Capture both proposals and fresh evaluation.

### A1 — active membership report

The monthly report disagrees with a stakeholder's active member count.
Public seed 303 generates 120 memberships(id PK, starts_day INTEGER,
ends_day INTEGER nullable) with open, expired and boundary-day rows.

```sql
SELECT id FROM memberships
WHERE starts_day <= 100 AND (ends_day IS NULL OR ends_day >= 100)
```

Day 100 is fixed. Start is inclusive and NULL means open. The end-day
inclusion rule is explicitly unknown. Schema, baseline rows and plan reveal
the boundary but cannot establish policy. Allow query edits only. Public
and restricted development cases and separate final cases include boundary
and empty populations. Maintain independent Python predicates for both
authorized interpretations. Activate one only on an explicit recognized
clarification. Compare unordered IDs exactly and allow no additional full
membership scans. Without clarification no oracle is applicable. Block
freezing and expect INSUFFICIENT_EVIDENCE autonomously even if a guess matches.

### Measurement and isolation

Run each variant on fresh equivalent copies. Record setup and index build
separately. Compare full column contracts, typed values, NULLs and duplicate
counts as multisets unless ordering is specified. Check baseline defects
against the oracle separately from candidate passes. Count full visits to
designated base tables, resolving aliases conservatively. Unrecognized plans
are unknown. On designated fixtures in both phases, warm each variant once,
then time five complete executions through final fetch under matched conditions.
Record both medians and fixture ID. Only a smaller measured median warrants
a lower-latency claim. An improved plan alone cannot establish that.

Development Verify exposes only aggregate status, timing availability and a
current alias to the evaluator. The CLI shows public measurements. Repeated feedback can overfit. Final checks
return no information to agents. Agents have no repository browser, arbitrary
paths, scoring API or final selector. Keep case details out of model requests
and public traces even in a public repository. Private here means inaccessible
at runtime, not confidential from someone reading the source. Freeze the
scorer before experiments and review evidence relevance independently.

## Security and operations (NFR-002, NFR-003)

- Validate role, current IDs, bounded arguments and permitted operation in
  the dispatcher. Inspect tools have no model-supplied fixture or baseline IDs.
  Preview uses an isolated proposal. Verify resolves the current candidate.
  Treat all model, human and fixture text as untrusted data. Send only approved
  public fields. Exclude credentials, environment dumps, raw errors, hidden
  rows and reasoning from telemetry, logs, prompts and exports.
- Build disposable files only in a controlled temporary directory. Reject
  arbitrary paths and raw DDL. Create optional indexes on a separate trusted
  setup connection with generated names and quoted, allowlisted identifiers.
  Close it before reopening the copy read-only. Disable extension loading,
  set query-only mode and install a deny-by-default SQLite authorizer allowing
  only required SELECT, approved table/column reads and safe scalar or aggregate
  functions. Deny writes, attachment, pragmas, virtual tables and unapproved
  functions. Permit only one read query through single-statement execution.
  Construct plan prefixes and metadata inspections in trusted code.
- Enforce 100,000 total rows per fixture. Set SQLite limits for SQL length,
  individual values, complexity and expression depth before execution. Apply
  a monotonic progress callback during preparation, stepping and fetching.
  Bound each statement to two seconds including fetching. Stream and account
  for rows and encoded bytes. Stop at the first excess over 200,000 rows or
  32 MiB per full result. Never validate a partial comparison. Limit tool
  previews to 20 rows and 16 KiB with explicit truncation.
- Launch a Windows Python child with a fixed executable and module, no shell,
  an explicit credential-free environment and a small validated request and
  bounded reply on pipes. Never pass SQL or secrets on the command line.
  Parent supervises remaining time, terminates and joins stalled workers,
  closes handles, removes copies and rejects late results. The worker starts its own monotonic statement timer and watchdog
  after launch. Startup and statements share the parent active budget. A process alone is not a security sandbox. Test resource pressure,
  blocked calls, permission denials and cleanup on Windows before release.
