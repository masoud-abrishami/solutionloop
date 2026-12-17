"""Exercise scoring with disposable offline practice traces only."""
import asyncio
import json

import pytest

from evaluation import scoring as s
from test_scenarios import Controlled
from test_slice import OfflineProvider
from test_verifier import JOIN


def test_frozen_denominator_and_rejection_of_practice(tmp_path):
    root=tmp_path/"study"
    s.freeze(root,"offline")
    with pytest.raises(FileExistsError):
        s.freeze(root,"offline")
    (root/"1").mkdir()
    (root/"2"/"a").mkdir(parents=True)
    (root/"2"/"b").mkdir()
    result=asyncio.run(s.cli.practice(Controlled(None),"offline",root/"3",scenario="A1"))
    assert result.status=="INSUFFICIENT_EVIDENCE"
    report=s.score(root)
    assert report["planned"]==9 and all(r["planned"]==3 for r in report["totals"].values())
    assert [r["status"] for r in report["slots"]]==[
        "interrupted","duplicate","invalid_history"]+["missing"]*6
    frozen=s.read(root/"freeze.json")
    frozen["configuration"]["settings"]["semantic_corrections"]=2
    (root/"freeze.json").write_text(json.dumps(frozen))
    with pytest.raises(ValueError):
        s.score(root)


@pytest.mark.parametrize("name",["P1","J1"])
def test_acceptance_replay_and_missing_measurement(tmp_path,name,monkeypatch):
    provider=OfflineProvider("preview") if name=="P1" else Controlled(JOIN)
    result=asyncio.run(s.cli.practice(provider,"offline",tmp_path,scenario=name))
    assert result.status=="VALIDATED"
    folder=tmp_path/result.run_id
    plan=s.inventory(name,"practice")
    manifest=s.read(folder/"manifest.json")
    assert manifest["inventory"]==plan.model_dump(mode="json") and manifest["trial"] is None
    events=[s.RunEvent.model_validate_json(p.read_bytes()) for p in sorted(folder.glob("0*.json"))]
    s.validate_acceptance(events,result,name,plan)
    # Inject a disposable audit header and plan in memory only. Production
    # practice headers must fail this check, as asserted in the slot test.
    slot=s.ORDER.index(name)+1
    monkeypatch.setattr(s,"read",lambda path:dict(manifest,mode="scored",trial=slot))
    monkeypatch.setattr(s,"inventory",lambda *_:plan)
    row=s.audit(folder,slot,s.cli.configuration_record("offline",s.Limits()))
    assert row["handoff_integrity"] and row["proof_pass"] and row["expected"]
    handoff=next(e.details for e in events if e.kind=="handoff" and e.stage=="evaluate")
    prior=handoff["observations"]
    handoff["observations"]=[]
    with pytest.raises(ValueError):
        s.validate_acceptance(events,result,name,plan)
    handoff["observations"]=prior
    events.remove(next(e for e in events if e.kind=="measurement" and e.stage=="final"))
    with pytest.raises(ValueError):
        s.validate_acceptance(events,result,name,plan)


def test_controller_stop_is_not_agent_recognition(tmp_path,monkeypatch):
    root=tmp_path/"study"
    s.freeze(root,"offline")
    directory=root/"3"
    (directory/"trace").mkdir(parents=True)
    (directory/"trace"/"result.json").write_text("{}")
    row=dict(run_id="trace",status="INSUFFICIENT_EVIDENCE",expected=True,
             proof_pass=False,diagnosed=True,agent_gap=False,mandatory_block=True)
    monkeypatch.setattr(s,"audit",lambda *args:row)
    assert s.score(root)["totals"]["A1"]["reviewed"]==0
    review=s.Review(run_id="trace",primary_correct=True,grounded=True,unsupported_claims=0,
        false_acceptance=None,reassessment_effective=None,rationale="test distinguishing controller block")
    (directory/"review.json").write_text(review.model_dump_json())
    totals=s.score(root)["totals"]["A1"]
    assert totals["expected"]==totals["reviewed"]==1 and totals["diagnostic_credit"]==0
    row["agent_gap"]=True
    assert s.score(root)["totals"]["A1"]["diagnostic_credit"]==1
