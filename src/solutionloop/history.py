"""Single-writer per-run history. Persist only explicitly selected records."""
import json
import os
from uuid import uuid4

from pydantic_core import to_jsonable_python
from .domain.records import RunEvent, require


def sanitized(data):
    raw = json.dumps(to_jsonable_python(data), indent=2, allow_nan=False)
    secret = os.getenv("LEHMUS_API_KEY","").strip()
    if secret:
        raw = raw.replace(json.dumps(secret)[1:-1], "[redacted]")
    return raw


class History:
    def __init__(self, root, budget):
        self.id = uuid4().hex
        self.directory = root / self.id
        self.directory.mkdir(parents=True)
        self.sequence = 0
        self.budget = budget
        self.stage = "intake"

    def write(self, name, data):
        target = self.directory / (name+".json")
        require(not target.exists())
        tmp = target.with_suffix(".tmp")
        try:
            with tmp.open("x", encoding="utf-8") as f:
                f.write(sanitized(data))
                f.flush()
                os.fsync(f.fileno())
            tmp.replace(target)
        finally:
            tmp.unlink(missing_ok=True)

    def log(self, kind, data):
        event = RunEvent(run_id=self.id,sequence=self.sequence+1,stage=self.stage,
                         kind=kind,details=to_jsonable_python(data),
                         usage=self.budget.usage())
        self.write(f"{event.sequence:06}",event)
        self.sequence += 1
        return event.id
