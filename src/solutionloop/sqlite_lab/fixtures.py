"""Deterministic P1 generator and independent Python projection."""
import hashlib
import json
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[3]
QUERY = "SELECT id, kind, occurred_at FROM events WHERE customer_id = 917 ORDER BY occurred_at, id"
DDL = "CREATE TABLE events(id INTEGER PRIMARY KEY, customer_id INTEGER, kind TEXT, occurred_at INTEGER)"


def manifests():
    cases = json.loads((ROOT / "evaluation/p1_cases.json").read_text())
    cases["public"] = [dict(seed=202, count=40000, matches=12)]
    seeds = set()
    for name in ("public", "development", "practice", "scored"):
        if not cases[name]:
            raise ValueError()
        for case in cases[name]:
            if case["seed"] in seeds:
                raise ValueError()
            seeds.add(case["seed"])
    return cases


def rows(seed, count, matches):
    if not (0 <= matches <= min(count,100) and count <= 100000):
        raise ValueError()
    rng = Random(seed)
    rare = set(rng.sample(range(1, count+1), matches))
    for i in range(1, count+1):
        customer = 917 if i in rare else (1 if i % 3 == 0 else rng.randrange(2, 900))
        yield i, customer, rng.choice(("sale","refund","login")), rng.randrange(3 if i in rare else 5000)


def expected(data):
    selected = [(i,kind,ts) for i,customer,kind,ts in data if customer == 917]
    return [list(row) for row in sorted(selected, key=lambda row: (row[2],row[0]))]


def checksum(data):
    return hashlib.sha256(json.dumps([DDL,data],separators=(",",":")).encode()).hexdigest()
