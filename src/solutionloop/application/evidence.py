"""One append-only observation map per run. Visibility is reset at each role."""
import json

from ..domain.records import Diagnosis, InvariantError, require, validate_refs


class CitationError(InvariantError):
    def __init__(self, path, eligible):
        super().__init__("validate_refs","unknown_reference",path,
                         "cite only current authorized observation handles")
        self.eligible = eligible


class Observations:
    def __init__(self,log):
        self.log = log
        self.records = {}
        self.visible = set()
        self.revision = None

    def begin(self,revision,items):
        self.revision = revision
        self.visible = set()
        for item in items:
            require(item.revision==revision and item.success and self.records[item.id]==item)
            self.visible.add(item.id)

    def issue(self,item):
        require(item.id not in self.records and item.revision==self.revision and item.success)
        self.records[item.id] = item
        self.visible.add(item.id)
        self.log("derived_evidence" if item.derived_from else "evidence",
                 dict(**item.model_dump(),handle=self.handle(item.id)))
        return self.public(item)

    def handle(self,identifier):
        require(identifier in self.visible)
        return "O"+str(list(self.records).index(identifier)+1)

    def public(self,item):
        data = dict(id=self.handle(item.id),source=item.source,observation=json.loads(item.observation),
                    success=item.success,truncated=item.truncated)
        if item.preview_input is not None:
            data["provisional_input"] = item.preview_input
        return data

    def history(self,identifiers):
        # Context for reassessment only. Old handles cannot authorize new findings.
        return [{k:v for k,v in self.public(self.records[i]).items() if k!="id"}
                for i in identifiers]

    def resolve(self,answer):
        """Check the entire submission before permitting even one correction."""
        items = answer.findings if isinstance(answer,Diagnosis) else (answer,)
        mapping = {self.handle(i):i for i in self.records if i in self.visible}
        missing = []
        for i,item in enumerate(items):
            path = f"result.findings.{i}.evidence" if isinstance(answer,Diagnosis) else "result.evidence"
            if len(set(item.evidence))!=len(item.evidence):
                raise InvariantError("validate_refs","duplicate_reference",path,"unique citations")
            missing.extend((path,r) for r in item.evidence if r not in mapping)
        if missing:
            # Only a single next-unissued ordinal is unambiguously outside all
            # earlier scopes. Never offer correction for a hidden or prior ID.
            eligible = (bool(mapping) and len(missing)==1 and
                        missing[0][1]==f"O{len(self.records)+1}" and not hasattr(answer,"query"))
            self.log("citation_denied",dict(visible=list(mapping),unknown_count=len(missing),
                                            path=missing[0][0],eligible=eligible))
            raise CitationError(missing[0][0],eligible)
        def bind(item):
            ids = tuple(mapping[r] for r in item.evidence)
            validate_refs(ids,self.records.values(),self.revision)
            return item.model_copy(update={"evidence":ids})
        if isinstance(answer,Diagnosis):
            return answer.model_copy(update={"findings":tuple(map(bind,items))})
        return bind(answer)

    def project_diagnosis(self,diagnosis):
        if not diagnosis:
            return None
        findings = tuple(f.model_copy(update={"evidence":tuple(map(self.handle,f.evidence))})
                         for f in diagnosis.findings)
        return Diagnosis(findings=findings)
