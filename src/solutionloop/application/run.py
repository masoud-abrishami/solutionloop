"""Bounded autonomous workflow. All phase decisions and freezes happen here."""
import asyncio
from hashlib import sha256
from ..domain.records import (Binding, Diagnosis, Gap, Candidate, Revision, RunResult, View, Evidence,
                              validate_refs, resolve_checks, verification_alias, Verdict, InvariantError)
from ..domain.decisions import revision_cost, route, freeze, finish, failure_status, lifecycle, reassess
from .budget import Exhausted
from .evidence import Observations
from ..domain.verification import certify
from ..domain.records import require


def verify_candidate(candidate, revision, key, inventory, phase, verify, budget, log):
    digest = sha256(candidate.payload.model_dump_json().encode()).hexdigest()
    require(candidate.id==key.candidate and candidate.digest==key.digest==digest
            and revision.id==candidate.revision==key.revision)
    rows = verify(revision,key,candidate.payload,phase,budget,inventory.partition)
    check = certify(inventory,key,phase,rows)
    for row in rows:
        log("measurement",dict(**row.model_dump(exclude_none=True),check=check.id,
                               public=row.fixture==inventory.development[0]))
    return check


def carry_diagnosis(revision, evidence, diagnosis, observations, log):
    """Rebind only unchanged public findings for a pure design restriction."""
    observations.begin(revision.id,())
    replacements = {}
    for old in evidence:
        item = Evidence(revision=revision.id,source=old.source,observation=old.observation,
                        derived_from=old.id,truncated=old.truncated,success=old.success)
        replacements[old.id] = item
        observations.issue(item)
    findings = tuple(f.model_copy(update={"evidence":tuple(replacements[i].id for i in f.evidence)})
                     for f in diagnosis.findings)
    current = diagnosis.model_copy(update={"findings":findings})
    identifier = log("diagnosis",dict(revision=revision.id,result=current,carried=True))
    return list(replacements.values()),current,identifier


def bind_evaluation(answer, scope, key):
    current = scope.invocation
    expected = {verification_alias(current,i):v.id for i,v in enumerate(scope.checks,1)}
    if any(v.binding != key or v.phase != "development" for v in scope.checks):
        raise InvariantError("binding","stale_check","result.checks",
                             "all checks must match the current binding and phase")
    if scope.check_refs != expected:
        raise InvariantError("binding","incorrect_mapping","result.checks",
                             "each alias must match its verification in execution order")
    refs = tuple(item.ref for item in answer.checks)
    scope.log("reference_review",dict(expected=list(expected),received_count=len(refs),
              received=[r if r in expected else "<unknown>" for r in refs[:scope.budget.limits.tools]]))
    resolved = resolve_checks(refs,expected)
    return Verdict(**answer.model_dump(exclude={"checks"}),checks=resolved)


def role_view(role,scenario,revision,observations,items,diagnosis,candidate,feedback,budget):
    observations.begin(revision.id,items)
    problem = scenario.model_dump(mode="json",include={"symptom","baseline","allowed","performance"})
    problem.update(requirements=list(revision.requirements),constraints=list(revision.constraints),
                   unresolved=[] if revision.clarification else list(scenario.unknowns),
                   operator_notes=list(revision.notes))
    prior = None
    if candidate and role!="diagnose":
        prior = candidate.payload.model_dump(mode="json",exclude={"evidence"})
        if role=="evaluate":
            prior["evidence"] = [observations.handle(i) for i in candidate.payload.evidence]
        else:
            prior["historical"] = True
    # A checkpoint can supersede the pending route before this handoff.
    reassessment = None
    if feedback and role != "evaluate":
        reassessment = dict(feedback, required_action=role)
        if role == "design":
            reassessment.pop("operator_action", None)
    remaining = {k:getattr(budget.limits,k)-v for k,v in budget.counts.items()}
    return View(role=role,problem=problem,observations=tuple(map(observations.public,items)),
                diagnosis=observations.project_diagnosis(diagnosis),candidate=prior,
                reassessment=reassessment,
                remaining=dict(remaining,active_ms=int(budget.check()*1000)))


async def run(history, load, preflight, role_call, tools_for, verify, inventory,
              interaction=None, amend=None):
    budget = history.budget
    log = history.log
    evidence, checks, gaps = [], [], ()
    observations = Observations(log)
    design_evidence = []
    reassessment = None
    revision = diagnosis = candidate = verdict = key = None
    state = None
    dev = None
    triggers = []
    phase = "scenario"
    status, reason = "FAILED", "intake"
    try:
        scenario = load()
        public = scenario.model_dump_json(exclude_defaults=True) + inventory.model_dump_json()
        phase = "preflight"
        fixture = preflight(budget)
        if fixture != scenario.checksum or fixture != inventory.development[0]:
            raise InvariantError("preflight","checksum_mismatch","scenario.checksum",
                                 "regenerated fixture must match the declared checksum")
        revision = Revision(scenario=scenario.scenario,requirements=scenario.requirements)
        config = sha256((public+fixture).encode()).hexdigest()
        log("revision",dict(record=revision,fixture=fixture,config=config))
        target = "diagnose"
        while True:
            phase = "transition"
            budget.check()
            if revision_cost(history.stage,target):
                budget.charge("revisions")
                if state == "checked":
                    state = lifecycle(state,"superseded")
                    log("superseded",dict(candidate=candidate.id))
            history.stage = target
            if target == "final":
                phase = "freeze"
                accepted = verdict.decision == "accept" and isinstance(diagnosis,Diagnosis) and not verdict.gaps
                freeze(key,dev,accepted)
                state = lifecycle(state,"frozen")
                log("freeze",key)
                phase = "sealed_verification"
                final = verify_candidate(candidate,revision,key,inventory,"final",verify,budget,log)
                checks.append(final.id)
                log("final",final)
                phase = "final_gate"
                status = finish(key,dev,final,accepted)
                if status in ("VALIDATED","REJECTED"):
                    state = lifecycle(state,"accepted" if status=="VALIDATED" else "rejected")
                reason = "sealed_"+final.outcome
                break
            if target == "diagnose":
                evidence.clear()
                diagnosis = None
            phase = "role_view"
            items = evidence
            if target=="evaluate":
                cited = set(candidate.payload.evidence)
                for finding in diagnosis.findings:
                    cited.update(finding.evidence)
                items = [item for item in evidence+design_evidence if item.id in cited]
            view = role_view(target,scenario,revision,observations,items,diagnosis,candidate,
                             reassessment,budget)
            log("handoff",dict(role=target,revision=revision.id,
                observations=[i.id for i in items],candidate=candidate.id if candidate else None,
                diagnosis=diagnosis_id if diagnosis else None, triggers=list(triggers)))
            certified = []
            def development():
                check = verify_candidate(candidate,revision,key,inventory,"development",verify,budget,log)
                certified.append(check)
                return check

            scope = tools_for(target,revision.id,budget,log,observations,
                              development if target=="evaluate" else None)
            phase = "agent"
            deadline = asyncio.timeout(budget.check())
            try:
                async with deadline:
                    answer = await role_call(view,scope)
                if deadline.expired():
                    raise Exhausted()
            except TimeoutError:
                if deadline.expired():
                    raise Exhausted() from None
                raise
            finally:
                # The audit inventory includes completed tools even on a failed
                # turn. It never authorizes citations or acceptance.
                checks.extend(v.id for v in scope.checks)
            budget.check()
            phase = "references"
            if target == "diagnose":
                if not scope.evidence:
                    raise InvariantError("diagnose","missing_probe","result.findings",
                                         "diagnosis requires an executed probe")
                if isinstance(answer,Gap):
                    validate_refs(answer.evidence,scope.evidence,revision.id)
                else:
                    for i, finding in enumerate(answer.findings):
                        validate_refs(finding.evidence,scope.evidence,revision.id,
                                      f"result.findings.{i}.evidence")
                evidence.extend(scope.evidence)
                diagnosis = answer
                diagnosis_id = log("diagnosis",dict(revision=revision.id,result=answer))
                unknowns = () if revision.clarification else scenario.unknowns
                reported = (answer.gap,) if isinstance(answer,Gap) else ()
                if reported or unknowns:
                    log("blocker",dict(model_gap=bool(reported),unresolved_requirements=len(unknowns)))
                gaps = tuple(dict.fromkeys(reported + unknowns))
                target = "design"
            elif target == "design":
                validate_refs(answer.evidence,evidence+scope.evidence,revision.id)
                if isinstance(answer,Gap):
                    triggers.append(log("design_gap",dict(revision=revision.id,result=answer)))
                    if answer.disposition=="investigate":
                        reassessment = dict(challenge=answer.gap,reason=answer.reason,
                            disputed=[f.claim for f in diagnosis.findings],
                            historical_observations=observations.history(answer.evidence))
                        target = "diagnose"
                    else:
                        gaps = (answer.gap,)
                else:
                    phase = "proposal"
                    digest = sha256(answer.model_dump_json().encode()).hexdigest()
                    candidate = Candidate[type(answer)](revision=revision.id,diagnosis=diagnosis_id,
                        prior=candidate.id if candidate else None,payload=answer,digest=digest)
                    key = Binding(revision=revision.id,candidate=candidate.id,digest=digest,config=config)
                    design_evidence = [e for e in scope.evidence if e.id in answer.evidence]
                    state = "proposed"
                    log("proposed",candidate)
                    if candidate.prior:
                        log("change",dict(candidate=candidate.id,prior=candidate.prior,
                                          triggers=triggers, evidence=answer.evidence))
                    triggers = []
                    target = "evaluate"
            else:
                require(certified==scope.checks)
                verdict = bind_evaluation(answer,scope,key)
                dev = scope.checks[-1]
                if not all((v.semantics,v.plan,v.constraints,v.timed)==
                           (dev.semantics,dev.plan,dev.constraints,dev.timed) for v in scope.checks):
                    raise InvariantError("verification","conflicting_checks","result.checks",
                                         "independent outcomes must agree")
                state = lifecycle(state,"checked")
                triggers.append(log("verdict",dict(binding=key,result=verdict,
                                                    assessments=answer.checks)))
                target = route(verdict.decision,dev.outcome)
                reassessment = dict(decision=verdict.decision,reasons=list(verdict.reasons),
                    gaps=list(verdict.gaps),objective=dev.model_dump(
                        include={"semantics","plan","constraints","timed"}),
                    previous_claims=[f.claim for f in diagnosis.findings],
                    historical_observations=observations.history(
                        [e.id for e in (items if target=="diagnose" else design_evidence)+scope.evidence]))
                if target == "INSUFFICIENT_EVIDENCE":
                    gaps = verdict.gaps or ("unresolved check",)
            if gaps:
                target = "INSUFFICIENT_EVIDENCE"
            budget.check()
            if (target!="INSUFFICIENT_EVIDENCE" and revision_cost(history.stage,target)
                    and budget.counts["revisions"]>=budget.limits.revisions):
                raise Exhausted()
            eligible = history.stage in ("diagnose","evaluate") or bool(gaps)
            if interaction and eligible and interaction.available(budget):
                phase = "checkpoint"
                interaction.present(diagnosis,candidate if state=="checked" else None,
                                    dev if history.stage=="evaluate" else None,
                                    target,gaps)
                feedback = interaction.ask(budget,revision.id,history.stage)
                log("feedback",feedback)
                budget.check()
                if feedback.choice=="invalid":
                    gaps = ("Input could not be applied safely",)
                elif feedback.choice=="submit":
                    updated,issue = amend(revision,feedback)
                    if issue:
                        gaps = (issue,)
                    elif updated.id!=revision.id:
                        revision = updated
                        config = sha256((public+fixture+revision.model_dump_json()).encode()).hexdigest()
                        log("revision",dict(record=revision,fixture=fixture,config=config))
                        triggers.append(feedback.id)
                        target = reassess(target,feedback.kind)
                        if reassessment and "decision" in reassessment:
                            reassessment["historical_verdict"] = True
                        if isinstance(diagnosis,Gap) or (scenario.unknowns and not revision.clarification):
                            target = "diagnose"
                        if target=="design":
                            evidence,diagnosis,diagnosis_id = carry_diagnosis(
                                revision,evidence,diagnosis,observations,log)
                        if target=="diagnose":
                            reassessment = dict(reassessment or {},operator_action="Review updated input and re-investigate",
                                previous_claims=[f.claim for f in diagnosis.findings]
                                if isinstance(diagnosis,Diagnosis) else [])
                        gaps = ()
                        key = dev = verdict = None
            if gaps:
                status,reason = "INSUFFICIENT_EVIDENCE","unresolved"
                break
        budget.check()
    except Exception as exc:
        if isinstance(exc,InvariantError):
            log("validation_error",dict(stage=history.stage+"."+phase,origin="controller",**exc.detail))
        elif phase != "agent" and not isinstance(exc,Exhausted):
            # ADK records its own more specific errors. Never stringify a local exception.
            frame = exc.__traceback__
            while frame.tb_next:
                frame = frame.tb_next
            code = frame.tb_frame.f_code
            log("validation_error",dict(stage=history.stage+"."+phase,origin="controller",
                validator=code.co_name, line=frame.tb_lineno, category=type(exc).__name__,
                path=phase, invariant="required "+phase+" checks must complete successfully"))
        expired = isinstance(exc,Exhausted) or budget.remaining() <= 0
        if expired:
            log("limit",dict(stage=history.stage+"."+phase,active_deadline=budget.remaining()<=0))
        status = failure_status(unsafe=isinstance(exc,ValueError),expired=expired)
        reason = history.stage+"."+type(exc).__name__
    log("terminal",dict(status=status,reason=reason, candidate_state=state,
                        validated=status=="VALIDATED"))
    result = RunResult(run_id=history.id,status=status,reason=reason,usage=budget.usage(),
                       candidate_id=candidate.id if candidate else None,
                       revision=revision.id if revision else None,evidence=tuple(observations.records),
                       checks=tuple(checks),gaps=gaps)
    history.write("result",result)
    return result
