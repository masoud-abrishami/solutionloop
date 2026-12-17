"""Deterministic input data only. No verification rules run inside SQL."""
from random import Random

TABLES = {
    "J1": {"orders":"id INTEGER PRIMARY KEY",
           "lines":"id INTEGER PRIMARY KEY, order_id INTEGER, cents INTEGER",
           "dispatches":"id INTEGER PRIMARY KEY, order_id INTEGER, sent_at INTEGER"},
    "A1": {"memberships":"id INTEGER PRIMARY KEY, starts_day INTEGER, ends_day INTEGER"},
}

BASE = {
    "J1": ("SELECT o.id, SUM(l.cents) AS total_cents, COUNT(d.sent_at) AS sent_count "
           "FROM orders o LEFT JOIN lines l ON l.order_id = o.id "
           "LEFT JOIN dispatches d ON d.order_id = o.id GROUP BY o.id"),
    "A1": ("SELECT id FROM memberships WHERE starts_day <= 100 "
           "AND (ends_day IS NULL OR ends_day >= 100)"),
}


def generate(case):
    name, seed, n = case
    if not (n == 0 or 8 <= n <= 10000):
        raise ValueError()
    rng = Random(seed)
    if name == "A1":
        members = [(1,100,100),(2,101,None),(3,99,None),(4,95,99),(5,100,101)][:n]
        for i in range(6,n+1):
            start = rng.randint(70,105)
            members.append((i,start,rng.choice([None,max(start,100),start+rng.randint(0,30)])))
        return {"memberships":members}
    if name != "J1":
        raise ValueError()
    orders = [(i,) for i in range(1,n+1)]
    lines = [(1,1,100),(2,1,100),(3,4,50)] if n else []
    dispatches = [(1,1,23),(2,1,None),(3,1,24),(4,3,42),(5,4,None)] if n else []
    for i in range(4,3*n+1):
        lines.append((i,rng.randint(5,n),rng.choice([0,10,10,175,500])))
    for i in range(6,3*n//2+1):
        dispatches.append((i,rng.randint(5,n),rng.choice([None,1,20,45])))
    return dict(orders=orders,lines=lines,dispatches=dispatches)
