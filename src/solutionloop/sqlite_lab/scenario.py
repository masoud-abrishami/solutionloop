from typing import Literal
from pydantic import Field, model_validator
from ..domain.records import Strict, Text, Reference, require, Scenario
from .fixtures import ROOT, QUERY


def load(name="P1"):
    from .datasets import BASE
    require(name in ("P1","J1","A1"))
    scenario = Scenario[str].model_validate_json((ROOT / f"scenarios/{name}.json").read_bytes())
    require(scenario.scenario == name and scenario.version == 1
            and scenario.seed == {"P1":202,"J1":101,"A1":303}[name]
            and scenario.baseline == BASE.get(name,QUERY)
            and scenario.allowed == (("create_index",) if name=="P1" else ("rewrite_query",))
            and bool(scenario.unknowns)==(name=="A1"))
    return scenario


REWRITE_PROPOSAL = (
    "Propose one read-only SQLite SELECT or WITH query preserving required column names. "
    "Only basic aggregates, conditional and NULL-handling functions are permitted. "
    "Cite evidence. Explain effects, alternative, tradeoff and reason."
)

EVALUATION_RULES = (
    "In checks assess each current verify result under its own id as the key. "
    "Each assessment covers all its cases. Never use observation or case ids as keys. "
    "Explain what semantics, plan and constraints imply for the proposal and claims. "
    "In timing explain what timed establishes without inferring speedup. "
    "Justify the decision in reasons. Recommend accept only if all pass. "
    "For accept, gaps must be an empty array. For insufficient, the gaps array must "
    "identify at least one unresolved issue. Put non-blocking limitations and tradeoffs in reasons."
)

INSTRUCTIONS = {
    "diagnose": ("Investigate the symptom with relevant probes. Finish with either ranked findings "
                 "citing evidence and uncertainty, or a gap with evidence and reason. "
                 "For unresolved mandatory requirements identify the missing fact in gap and "
                 "explain in reason why the observations cannot establish it. Treat unresolved questions as unknown, never as positive requirements. Implementation "
                 "does not establish policy. Do not assume a missing rule."),
    "design": "Design one permitted index. Explain effects, tradeoff, alternative and reason, citing observation IDs. If blocked give gap, reason, evidence and disposition.",
    "evaluate": ("Call verify first. Independently challenge the diagnosis and candidate. Use rediagnose for unsupported premises, redesign for candidate defects or insufficient for missing policy. Continue for optional probes only if needed. "
                 + EVALUATION_RULES),
}

Column = Literal["id", "customer_id", "kind", "occurred_at"]


class Index(Strict):
    table: Literal["events"]
    columns: tuple[Column, ...] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def unique(self):
        require(len(self.columns) == len(set(self.columns)))
        return self


class Proposal(Strict):
    index: Index
    effects: Text
    tradeoff: Text
    alternative: Text
    reason: Text
    evidence: tuple[Reference, ...] = Field(min_length=1)


class Query(Strict):
    query: Text


class Rewrite(Strict):
    query: Text
    effects: Text
    tradeoff: Text
    alternative: Text
    reason: Text
    evidence: tuple[Reference, ...] = Field(min_length=1)


def amend(revision, feedback):
    """Only supported predicates can change the independent checks."""
    from ..domain.records import Revision
    content = feedback.content
    rule, constraints = revision.clarification, revision.constraints
    note = f"{feedback.kind}: {content}"
    if note in revision.notes:
        return revision, None
    if feedback.kind=="clarify":
        if (revision.scenario!="A1" or content not in ("inclusive","exclusive")
                or rule and rule!=content):
            return revision,"Unsupported or conflicting semantics"
        rule = content
    if feedback.kind=="constraint":
        if (revision.scenario!="P1" or constraints or
                content not in ("single-column","include-timestamp")):
            return revision,"Unsupported or conflicting constraint"
        constraints = (content,)
    requirements = revision.requirements
    if feedback.kind=="clarify":
        requirements += (f"The end day is {rule}.",)
    if feedback.kind=="constraint":
        requirements += (("Use exactly one index column." if content=="single-column"
                          else "The index must include occurred_at."),)
    return Revision(scenario=revision.scenario,number=revision.number+1,parent=revision.id,
                    requirements=requirements,forbidden=revision.forbidden,
                    notes=revision.notes+(note,),feedback=revision.feedback+(feedback.id,),
                    clarification=rule,constraints=constraints),None
