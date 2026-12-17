import json
import pytest
from solutionloop.history import History
from solutionloop.application.budget import Budget


def test_audit_objects_and_redaction(tmp_path,monkeypatch):
    monkeypatch.setenv("LEHMUS_API_KEY","sensitive-placeholder")
    h = History(tmp_path,Budget())
    h.log("test",dict(value="sensitive-placeholder",nested={"ok":True}))
    event = (h.directory/"000001.json").read_text()
    assert "sensitive-placeholder" not in event
    assert json.loads(event)["details"]["nested"]["ok"] is True
    with pytest.raises(ValueError):
        h.write("000001",{})
    assert not list(h.directory.glob("*.tmp"))


def test_storage_failure(tmp_path,monkeypatch):
    from pathlib import Path
    def fail(*args):
        raise OSError()
    h = History(tmp_path,Budget())
    monkeypatch.setattr(Path,"replace",fail)
    with pytest.raises(OSError):
        h.write("result",{})
    assert not list(h.directory.iterdir())


def test_cli_storage_failure(tmp_path,monkeypatch,capsys):
    from solutionloop import cli
    import sys
    def fail(*args):
        raise OSError("private")
    monkeypatch.setattr(sys,"argv",["solutionloop","practice"])
    monkeypatch.setattr(cli,"configuration",lambda: ("offline",None))
    monkeypatch.setattr(cli,"ROOT",tmp_path)
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def dummy(_):
        yield None
    monkeypatch.setattr(cli,"client_for",dummy)
    monkeypatch.setattr(History,"write",fail)
    assert cli.main()!=0
    out=capsys.readouterr().out
    assert "FAILED" in out and "private" not in out
    assert not list(tmp_path.rglob("result.json"))
