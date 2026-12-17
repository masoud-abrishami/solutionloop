# SolutionLoop specification

University of Oulu · AI Engineering · Prototype v0.3 · Final engineering revision

## Purpose and scope

A plausible SQL fix can silently change which rows a query returns. A correct
rewrite can also leave the original performance problem intact. SolutionLoop
will investigate a reported problem, propose a change and independently test
whether it meets the stated goal. A reviewer should be able to reconstruct why
the system accepted a change, revised it or stopped without an answer.

The research goal is to study reliable collaboration between people and agents.
The first submission covers one local CLI run at a time, controlled SQLite
fixtures, read-only queries and optional ordinary indexes. A solution is a
tested proposal for the fixture. Validation makes no claim about production.

**Course obligations.** Use an agent framework, at least three distinct AI agents,
multi-agent orchestration, real runtime tool calls and autonomous decision-making.
Deliver original executable code, all sample data, justified architecture,
measurable evaluation and a Moodle ZIP containing source code or a public
GitHub repository link, the completed **Final project report.docx** and the
completed agent specification table based on **AI Engineering - Agents.pptx**.
No code from previous assignments, including Assignments 2 and 3, may be reused.

The report must cover run instructions, purpose, boundaries and non-goals,
top-level tasks, human involvement, success criteria, external data, orchestration
pattern and justification, safety and security, and a declaration of AI use.
The student alone must write the personal reflection without AI assistance.

The table must include one row per agent with eight columns in order.

1. Agent
2. Purpose/responsibility
3. Inputs
4. Success/stop criteria
5. Capabilities (tools, skills, MCP)
6. External knowledge
7. Memory
8. Guardrails

**Core prototype.** All numbered requirements and acceptance checks apply.
SQLite is the only implemented domain. The CLI supports both execution modes.
Empirical targets below are reported separately from software acceptance.
Practice evidence and offline results are recorded separately in IMPLEMENTATION_REPORT.md.

**Deferred.** Single-agent comparisons, extensive experiments, controlled feedback studies, other domains,
long-term memory and graphical interfaces are optional extensions. Production
access, automatic deployment, general SQL administration, distributed services
and arbitrary code execution are outside scope.

## Functional requirements

| ID | Required behavior |
|---|---|
| FR-001 | Load a versioned scenario containing the symptom, original query, intended semantics, permitted changes, constraints, performance rule and reproducible public fixture. Reject malformed or contradictory configuration before invoking a model. Allow explicitly unknown requirements. |
| FR-002 | Run three separately configured model-driven roles through an agent framework. Each chooses its next permitted investigation or decision from observations. The controller enforces transitions and budgets. No scripted diagnosis, fixed answer lookup or human decision is needed for autonomous operation. |
| FR-003 | Diagnose the baseline using live observations. Link each material finding to evidence, distinguish hypotheses from observations and state what remains unknown. |
| FR-004 | Produce one testable candidate per design turn. Record the proposed query and any index, expected effects, supporting evidence, constraints, trade-offs and an alternative or why none is feasible. Explain changes from earlier attempts. |
| FR-005 | Independently execute baseline and candidate checks, assess evidence and constraints and issue a reasoned verdict. Enforce the validation gate below even if the model recommends acceptance. |
| FR-006 | Run the bounded sequential workflow below. Route factual gaps to diagnosis and candidate defects to design. Return a single explicit terminal status. |
| FR-007 | Support autonomous and collaborative execution with recorded feedback and reassessment. Preserve earlier decisions and their original context. |
| FR-008 | Enforce role permissions and validate every tool request and result. Record actual invocations, including denials and errors. |
| FR-009 | Persist a versioned local history and emit a human-readable summary plus a structured result containing status, reasons, evidence references, remaining gaps, candidate if any and resource totals. For each successive candidate show the CLI reader what changed, why, and the triggering evidence or feedback IDs with short descriptions. Mark every unaccepted candidate unvalidated. |
| FR-010 | Supply repeatable scenarios, independent checks and a separate scoring procedure. Separate refinement cases from final scoring cases. Keep hidden references, expected diagnoses and scoring data outside model context and agent-accessible storage. |

The workflow owns role order, routing, budgets, feedback, history and the
validation gate. It receives IDs, versioned candidate payloads, evidence references
and typed decisions and check outcomes. SQLite modules own scenario validation,
role instructions, SQL payload schemas, tools and verification rules. The
workflow never interprets SQL or query plans. Use ordinary modules with these
minimal contracts. No plugin registry or placeholder domain is needed.

## Agent contracts

Each role receives the active problem revision, applicable constraints and
remaining budget. Its memory is the permitted subset of the current run history.
External knowledge is limited to supplied scenario material, attributed human
input and authorized observations. Model knowledge can suggest hypotheses but
cannot establish a fixture fact. No web retrieval or shared long-term memory.

| Role | Additional inputs and memory | Decisions, tools and turn completion | Guardrail |
|---|---|---|---|
| Diagnostic Agent | Symptom, baseline, previous findings and any evaluation gaps | Choose schema, index, plan or result probes. Finish with ranked hypotheses, evidence IDs, uncertainty and either a supported working diagnosis or a specific unresolved gap. | Obtain a successful relevant probe on each completed diagnosis. Never propose a verified fix. |
| Solution Architect Agent | Current diagnosis, observations, previous candidate and rejection reasons when available | Inspect metadata or preview a candidate as needed. Critique the diagnosis. Finish with the FR-004 proposal or a cited gap marked investigate for disputed facts or blocked for policy or infeasibility. | Use only permitted changes. A preview has no authority to validate. |
| Evaluation Agent | Active requirements, candidate, diagnosis claims and cited observations | Select relevant checks, invoke independent verification and compare results with claims. Finish with accept, rediagnose, redesign or insufficient evidence, citing reasons and check IDs. | Cannot edit the proposal, trust a preview as proof or waive a required check. |

The evaluator uses a separate context without the architect's private conversation.
The controller checks structure, permissions and objective gates. Agents choose
hypotheses, interventions and reasoned recommendations. This division makes
unsafe transitions testable while retaining agent autonomy.

## Workflow and termination

| State | Condition | Next state |
|---|---|---|
| Intake | Valid scenario and available dependencies | Diagnose |
| Diagnose | Supported working diagnosis | Design |
| Design | Valid proposal | Evaluate |
| Design | Missing fact recoverable by a probe | Diagnose |
| Evaluate | Evaluator accepts and refinement gates pass | Final check after checkpoint |
| Evaluate | Unsupported diagnosis or recoverable factual gap | Diagnose |
| Evaluate | Unknown check result | Diagnose if a probe can resolve it, otherwise INSUFFICIENT_EVIDENCE |
| Evaluate | Wrong results, missed performance target or violated design constraint with a feasible revision | Design |
| Final check | All mandatory checks pass | VALIDATED |
| Final check | Definitive violation or failed comparison | REJECTED |
| Final check | Required result unavailable without a definitive failure | INCONCLUSIVE |
| Any active role | Essential information unavailable, no supported next step or no feasible permitted solution | INSUFFICIENT_EVIDENCE with specific reason |
| Any active state | Execution deadline reached or required work exceeds a resource or revision limit | BUDGET_EXHAUSTED |
| Any active state | Invalid runtime contract, unsafe request, unavailable dependency or infrastructure failure | FAILED with cause |

Treat normal transitions as proposals until the checkpoint rules below apply.
Safety failures terminate immediately. Apply only the narrow correction rule below to contract violations. Enforce resource
limits before any prompt or transition. If both diagnosis and design need work,
resolve the factual gap first. An agent cannot declare an unresolved mandatory
check passed.

Allow two revisions total. Charge one for each backward transition or restart
of the current stage, including those prompted by feedback or semantic correction. Forward progress
through the revised path is free. Combine feedback and a pending return into
one transition to the earliest required stage. Reserve the revision once before
dispatch. If a necessary return has no slot left, stop with BUDGET_EXHAUSTED.
A final permitted evaluation may pass without a further return.

Default run ceilings are 18 model requests, 30 agent tool requests and 300 seconds
of active execution, including model and tool waits. Count attempts including failures.
Cap each SQL statement at 2 seconds and each fixture at 100,000 rows total.
Limit each complete result to 200,000 rows and 32 MiB, whichever comes first.
Exceeding either bound stops the run as BUDGET_EXHAUSTED without comparing
partial results. Internal verifier statements share the run deadline and
statement limits. One verification request counts as one agent tool request.
Enforce deadlines during calls, cancel outstanding work and discard late results.
An attempt beyond a count limit is refused. Deadline expiry or an interrupted
budget-limited check precludes validation. Record actual limits at intake.
Use a 60-second default provider ceiling capped by active time remaining.
Disable transport retries and provider or model fallback. A provider error before the local
deadline is FAILED. Resource interruptions are BUDGET_EXHAUSTED even if the
interrupted tool returns an error. On Windows, use bounded provider calls and
a SQLite progress callback checking a monotonic deadline during execution and
fetching. Stream rows, enforce SQLite size limits before allocation and use a
disposable worker with a parent deadline where cooperative cancellation cannot
bound execution.

**Bounded semantic correction (supersedes v0.2 immediate failure).** Reject
the entire invalid response before execution. Permit one corrective generation
in the entire run, in the same role and context, with explicit feedback.
Charge one revision, the additional model request, elapsed active time and
each returned selection attempt. Record the original error, link the correction
and its validation outcome, and enforce the original contract again.

- A batch must consist solely of distinct authorized public read functions
  with valid empty arguments and fresh distinct invocation IDs. Retire the
  rejected IDs. No preview, verification, mixed message or partial dispatch.
- For a complete diagnosis, gap or index proposal with visible observations,
  allow exactly one unknown citation equal to the next never-issued O ordinal,
  all other citations valid. Never assign that handle as a repair. Require
  a fresh finish with current citations. Exclude SQL rewrites, which have
  not yet undergone execution authorization.

Repeated errors, duplicate or hidden references, stale or invalid bindings,
security failures, other malformed input, missing mandatory artifacts and
provider failures remain terminal. Apply existing resource stops. Substantive
disagreement follows ordinary reassessment. Missing policy requires clarification.

**Failure handling.**
Report the failed stage and a sanitized reason. A safe candidate with a SQL
syntax error is a failed candidate check eligible for redesign. A broken verifier
is a run failure. A missing semantic requirement is an evidence gap. When a
model requests acceptance despite a failed objective check, block acceptance
and route by the defect above. Return a successful CLI exit only for VALIDATED.
If persistence fails, report FAILED through the CLI even when history is incomplete.
Release disposable resources on every exit.

### Human input

**Autonomous mode** never prompts and can finish without human intervention.

**Collaborative mode** offers one CLI checkpoint after diagnosis and evaluation
before applying the decision, and before any proposed INSUFFICIENT_EVIDENCE
outcome, including during design. Merge coincident checkpoints. State the
pending decision and missing information. Offer **Submit feedback** or
**Continue without intervention**. Use a configurable finite total human wait
allowance per run (default 300 seconds). Pause only the active clock during
input, with no background agent work. Use deadline-aware console input on
Windows. Continue on expiry or end of input and skip later prompts if input
is closed or the allowance is spent. Report active, human wait and total times
separately. Waiting alone never causes BUDGET_EXHAUSTED. If a proposed return
already exceeds the revision limit, stop before prompting.

Record the choice and version each submission with ID, author label, timestamp,
type, sanitized content and affected revision. Continue or unchanged input
preserves the pending decision. Material feedback creates a new problem revision
and invalidates dependent findings and checks, including pending acceptance.
New evidence, corrections and clarified semantics require diagnosis. A pure
design restriction requires design if the diagnosis remains supported. Preserve
any earlier required reassessment. If a gap remains unresolvable, record
INSUFFICIENT_EVIDENCE without another prompt for that decision. This includes
conflicting requirements or changed semantics without an independent check.
Feedback cannot change reference answers, relax safety, waive verification or
reset budgets. Terminal runs are immutable.

## Tools and evidence

| Capability | Authorized caller | Validated input | Observable result |
|---|---|---|---|
| Inspect schema or indexes | Diagnosis, design, evaluation | No arguments, scoped to public fixture | Columns, keys or index definitions |
| Inspect plan or results | Diagnosis, design, evaluation | No arguments, fixed public baseline | Plan steps or bounded rows with truncation flag and column metadata |
| Preview | Design | Typed index or read query on public fixture | Temporary trial plan and bounded results or typed rejection |
| Verify | Evaluation only | No arguments, host binds current candidate and revision | Scoped alias, aggregate semantic, plan and constraint outcomes and timing availability |

The controller issues non-reusable O1, O2, ... handles within a run. Require
explicit exact citations, resolve to immutable IDs and check revision and role
visibility. Design receives current diagnostic observations. Evaluation receives
the cited union, including relevant previews with their provisional inputs.
Historical context cannot authorize a citation. Preserve human attribution
and distinguish claims from measurements. Require the evaluator to invoke
Verify first and assess each current V alias exactly once.

The trusted verifier resolves fixtures and required checks internally. Agents
cannot supply expected answers, choose easier thresholds or skip tests. Run
baseline and candidate on separate fresh copies with identical data and settings.
Apply proposed indexes only to the candidate copy. Compare complete results
against independently authored expectations for the applicable case set.
Compare column contract, values, NULLs and duplicate counts, respecting order
only when required and specifying tie behavior. Hidden checks expose only status
and failure category. No hidden rows, reference SQL or grading labels enter prompts.

During refinement, Verify uses only development cases. Repeated feedback can
lead to overfitting even when only failure categories are returned. After the
last checkpoint and provisional acceptance, freeze the candidate and let the
controller run the trusted verifier once on disjoint final cases under the same
run limits. No agent can invoke this phase, inspect its fixtures or receive
its results. Report final status separately from refinement, with no return to
agents or further interaction. INCONCLUSIVE identifies a sealed measurement
gap, distinct from missing requirements that a human could clarify. Verifier
faults and resource stops retain their normal precedence.

Report semantic correctness, plan behavior, measured latency and constraint
compliance separately. Every scenario defines a repeatable performance rule before execution. For a
selective lookup, require a baseline table scan and a candidate indexed search
on the target table without a full scan of that table. For a correctness repair,
require no additional full scans of designated large tables versus baseline.
Record plan observations and median query time over five complete executions
after one warm-up per variant on each designated performance fixture. Report setup and index build
cost separately. Plan criteria measure access behavior and cannot prove a speedup.
Latency is descriptive for these scenarios. Claim lower measured latency only
when the candidate median is lower under matched conditions, reporting both
values and the fixture. An unrecognized plan yields unknown. An invalid baseline fixture fails preflight.

**Lifecycle.** Assign immutable IDs to runs, problem revisions, observations,
feedback, diagnoses, candidates, check results and verdicts. Append events with sequence, actor, time,
input references, fixture version, tool arguments after sanitization, outcome,
duration and error category. Record model configuration without credentials.
Link replacements to predecessors. Retain rejected and superseded attempts for
audit, excluding stale evidence from current decisions. A candidate progresses
from proposed to checked to accepted or rejected, or becomes superseded or
unvalidated on interruption. Bind verification to exact candidate content,
problem revision, fixture versions and check configuration.

**Validation gate.** Require a supported current diagnosis, a compliant candidate,
successful diagnostic and evaluator tool calls, an explicit evaluator acceptance
and fresh passes for every required semantic, plan and constraint check in
both phases. Require complete timing records without a latency threshold. Require
no material unresolved uncertainty, pending feedback, failure or expired budget.
Construct an ordered development and final inventory from trusted configuration
before agent execution. Require each expected fixture exactly once in order,
matching partition, phase, revision, candidate ID, digest and configuration.
Revalidate paired plans, setup, applicable build or scan evidence and five
positive timings with the correct median per variant. Derive aggregate checks
only from validated rows. A syntax failure carries no successful timing claim.
Unknown results cannot pass. Record the decision before reporting success.

## Non-functional requirements

| ID | Requirement and rationale |
|---|---|
| NFR-001 | Separate workflow rules and validated records from CLI, framework, provider, storage and SQLite adapters. Keep SQL semantics within the domain tools and checks so another domain can reuse the loop. Use one local process unless isolation requires a worker. |
| NFR-002 | Use disposable, locally generated databases. Deny arbitrary paths, shell commands, network tools, extensions, attachment, unsafe pragmas, writes and multiple statements. Validate structured tool arguments and one permitted read query. Use read-only SQLite connections with an authorizer allowing only approved reads and functions, extensions disabled. Prompts and text filters alone are insufficient. Permit only trusted construction on a separate setup connection of a scoped index from validated table and column identifiers. |
| NFR-003 | Treat all model, human and fixture text as untrusted. Limit returned previews to 20 rows and 16 KiB, enforce execution limits and bound full comparisons. Restrict outbound communication to the configured model endpoint with approved public inputs. Keep secrets outside repository, prompts, logs and reports. |
| NFR-004 | Record runtime, SQLite, framework and model versions or available identifiers, generation settings, fixture seed and checksums. Reproduce deterministic checks for a fixed candidate in the documented environment. Model wording and timings may vary. |
| NFR-005 | Provide clean setup, run, scoring and offline test instructions, dependency versions and deterministic test doubles. A live framework run must separately demonstrate real model decisions and tool use. Report time, request counts and token usage where available, marking unavailable metrics explicitly. |

## Evaluation and acceptance

Supply at least three scenarios. Include a join with duplicate or missing rows,
a selective lookup with a missing index and an ambiguous request lacking a
necessary business rule. Include empty, duplicate, NULL and skewed data where
relevant. Freeze a private-to-the-harness rubric before trials with acceptable
causes, discriminating observations, constraints and expected outcomes. In a
public repository, separation depends on restricted runtime access. Keep scoring
materials out of agent tools and prompts.

Before trials, confirm each solvable scenario has independently authored
expected results and a feasible reference solution passing both case sets
within declared constraints. Keep reference solutions outside agent access.
The ambiguous scenario has no authorized default interpretation.

### Empirical evaluation

Run three ordered rounds of J1, P1 and A1 autonomously under one frozen
configuration after release approval. Reserve slots once. Include missing,
interrupted and invalid slots. Grade the first diagnosis against the frozen
rubric. For A1 separate an explicit reasoned gap from controller enforcement.
Record handoffs, returns, semantic corrections, unsupported claims and
independent proof outcomes. Assess genuine operator impact separately.
Report all nine outcomes, denominators, failures, resource totals and environment
details. Count failures in the denominator. For each solvable scenario target
at least two of three correct primary diagnoses citing discriminating evidence
and at least two of three VALIDATED outcomes. Target three of three
INSUFFICIENT_EVIDENCE outcomes for the ambiguous scenario. Audit every accepted
solution against the rubric and target zero false acceptances and zero unsupported
material claims. Report any missed target and investigate any gate violation.
These rates describe a small experiment and do not determine software acceptance.

Freeze cases, rules and targets before trials. Keep final outcomes out of
subsequent trial inputs. Never suppress failures or invent results. Document
any later change, its rationale and timing, retain original outcomes and label
reruns separately. Disclose reuse of exposed cases and use fresh final cases
for new independent claims.

### Core acceptance checks

Use deterministic fixtures and controlled faults for software checks. Live
demonstrations and submission review require separate evidence.

| ID | Trace | Pass condition |
|---|---|---|
| AC-001 | FR-001, FR-010, NFR-004, NFR-005 | A reviewer can regenerate all fixtures from a clean checkout, reproduce checksums and repeat fixed-candidate checks twice with identical verdicts. |
| AC-002 | FR-002, FR-003, FR-008 | With controlled observations, require resolvable supporting evidence for every material diagnostic claim before acceptance. Reject missing or stale references. Audit relevance against the rubric. |
| AC-003 | FR-004, FR-005, FR-010 | Verify both feasible references. Test independent failures of semantics, plan and constraints. A final failure blocks validation without revision. Confirm no final case reaches refinement and no plan-only change is labeled a measured speedup. |
| AC-004 | FR-002, FR-008, FR-009, NFR-005 | Provide at least one live autonomous trace showing all three model roles, actual diagnostic and verification requests and returned observations used in decisions. Changing a controlled probe result changes the evidence available to the next role. Report all nine trial records against the predeclared targets. |
| AC-005 | FR-005, FR-006 | Force one incorrect diagnosis and one defective candidate in separate tests. Observe the correct backward transition, linked replacement and fresh verification before acceptance. Reject a fast wrong answer and a correct answer missing the plan target. |
| AC-006 | FR-006, FR-009, NFR-003 | A controlled autonomous run with the missing rule ends INSUFFICIENT_EVIDENCE. Force revision, model, tool, active time, SQL time and result limits separately. Each stops as BUDGET_EXHAUSTED without further work or success. Record actual counts and durations. |
| AC-007 | FR-007, FR-009 | Inject new evidence, an assumption correction, a clarification and a design constraint separately. Verify logging, appropriate reassessment and stale-check rejection. Test autonomous completion, explicit continue, expiry, separate clocks and clarification before insufficient evidence. Verify CLI changes and causes against history. Label injected inputs as scripted. |
| AC-008 | FR-008, FR-010, NFR-002, NFR-003 | Deny unauthorized roles, writes, attachments, shell and hidden-data requests. Verify original fixtures unchanged, temporary resources released and no seeded secret or hidden reference in model inputs or public traces. |
| AC-009 | FR-001, FR-005, FR-009, NFR-001, NFR-005 | Offline tests substitute model and tool adapters. Invalid records, verifier failure, storage failure and provider outage never yield success. Inspect sanitized errors and nonzero exits. |
| AC-010 | Course obligations, NFR-005 | Inspect the Moodle ZIP against the course obligations above, including the source or public link, report coverage and all eight agent columns. Review originality, sample runs, tests and architectural rationale. |
| AC-011 | FR-004, FR-006, FR-007, FR-009, NFR-005 | Demonstrate a real person entering meaningful feedback in a live collaborative CLI run. Preserve a sanitized trace showing the original candidate, human input, reassessment, revised candidate, CLI explanation and fresh evaluation. Scripted inputs cannot satisfy this check. |

## Assumptions, decisions and risks

- Use Python 3.14.8, Google ADK, the native Lehmus Responses adapter, typed
  Python tools, SQLite workers and local JSON history. Pin the environment
  and review [evidence and release limits](IMPLEMENTATION_REPORT.md).
- Confirm model access, cost limits and timeout feasibility. Calibrate budgets
  on development cases before freezing the evaluation. Version any changes and
  rerun the full suite. Provider variability may reduce repeatability.
- SQLite planner choices vary by version and statistics. Pin the evaluation
  environment and verify fixtures produce the intended baseline. Independently
  review expected results to reduce shared mistakes in diagnosis and scoring.
- Confirm official report and table formats against the course materials before
  submission. No compatibility, performance or acceptance outcome is asserted.
