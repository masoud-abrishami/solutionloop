from pydantic import create_model

from ..domain.records import Diagnosis, Gap, DesignGap, Recommendation, Strict, Text, Turn, require
from ..sqlite_lab.scenario import Proposal, Rewrite


class Slot(Strict):
    semantics: Text
    plan: Text
    constraints: Text
    timing: Text


def schema_for(role, rewrite=False, aliases=()):
    if role=="diagnose":
        return Turn[Diagnosis | Gap]
    if role=="design":
        return Turn[Rewrite | DesignGap] if rewrite else Turn[Proposal | DesignGap]
    # Freeze this invocation's authorized keys into one request/response type.
    require(role=="evaluate" and aliases and len(set(aliases))==len(aliases))
    checks = create_model("Checks", __base__=Strict,
                          **{alias: (Slot, ...) for alias in aliases})
    result = create_model("Evaluation", __base__=Recommendation, checks=(checks, ...))
    return Turn[result]


def contract(role, turn):
    return {"text": {"format": {"name": role, "type": "json_schema", "strict": True,
                                "schema": turn.model_json_schema()}}}
