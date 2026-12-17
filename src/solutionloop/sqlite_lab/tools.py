"""All tool arguments are scoped to one public case by the host."""
import json
from .fixtures import DDL, manifests
from .scenario import Index, Query
from . import rewrites
from .datasets import TABLES
from .verify import measure
from ..domain.records import Evidence, require, verification_alias

READ = ("schema","indexes","plan","results")
PERMITTED = {"diagnose":READ,"design":READ+("preview",),"evaluate":READ+("verify",)}


class Tools:
    def __init__(self, role, revision, budget, log, scenario, observations, check):
        self.scenario = scenario
        self.rewrite = scenario!="P1"
        self.allowed = PERMITTED[role]
        self.revision = revision
        self.budget = budget
        self.log = log
        self.observations = observations
        self.check = check
        self.invocation = budget.counts["revisions"]+1
        self.evidence = []
        self.checks = []
        self.check_refs = {}

    def invoke(self, name, arguments):
        require(name in self.allowed)
        if name == "verify":
            require(not arguments and self.check is not None)
            check = self.check()
            self.checks.append(check)
            self.log("development",check)
            # Each return to evaluation requires a revision. The map lives only
            # for this invocation and never includes final or previous checks.
            alias = verification_alias(self.invocation, len(self.checks))
            self.check_refs[alias] = check.id
            self.log("check_reference",dict(alias=alias,id=check.id,binding=check.binding))
            return dict(id=alias, **check.model_dump(include={"semantics","constraints","plan","timed"}))
        truncated = False
        if self.rewrite:
            data,truncated = self.query_observation(name,arguments)
        elif name == "schema":
            require(not arguments)
            data = DDL
        else:
            if name == "preview":
                index = Index.model_validate_json(json.dumps(arguments))
            else:
                require(not arguments)
                index = None
            result = measure(manifests()["public"][0],index,self.budget)
            if name == "results":
                data = result["rows"][:20]
                truncated = len(result["rows"]) > 20
            elif name == "indexes":
                data = result["columns"]
            elif name == "plan":
                data = result["plan"]
            else:
                data = {k:result[k] for k in ("plan","median_ns","columns")}
        raw = json.dumps(data)
        require(len(raw.encode()) <= 16384)
        item = Evidence(revision=self.revision,source=name,observation=raw,truncated=truncated,
                        preview_input=arguments if name=="preview" else None)
        self.evidence.append(item)
        return self.observations.issue(item)

    def query_observation(self,name,arguments):
        if name!="preview":
            require(not arguments)
        if name=="schema":
            return TABLES[self.scenario],False
        if name=="indexes":
            return [],False  # Both generated schemas have only integer primary keys.
        sql = Query.model_validate(arguments).query if name=="preview" else None
        result = rewrites.trial(rewrites.cases(self.scenario)["public"][0],sql,self.budget)
        if result.get("syntax"):
            return {"syntax_error":True},False
        if name=="plan":
            return result["plan"],False
        data = dict(columns=result["names"],rows=result["rows"][:20])
        if name=="preview":
            data["plan"] = result["plan"]
        while data["rows"] and len(json.dumps(data).encode())>16384:
            data["rows"].pop()
        return data,result["overflow"] or len(result["rows"])>len(data["rows"])
