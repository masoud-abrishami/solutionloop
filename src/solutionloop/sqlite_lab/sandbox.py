"""Disposable worker. Typed case IDs and optional SELECT text arrive on stdin."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
from time import monotonic, perf_counter_ns

if __name__ == "__main__":
    from fixtures import DDL, QUERY, rows
    from datasets import TABLES, generate

COLUMNS = ("id","customer_id","kind","occurred_at")


def restrict(db, tables=None):
    allowed = tables or {"events":COLUMNS}
    db.execute("PRAGMA query_only=ON")
    if hasattr(db, "enable_load_extension"):
        db.enable_load_extension(False)
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
    db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 4096)
    db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 40)
    db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 32)
    db.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 8)
    db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 0)
    db.setlimit(sqlite3.SQLITE_LIMIT_VDBE_OP, 20000)

    def authorize(op, table, column, database, trigger):
        if op == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if (op == sqlite3.SQLITE_READ and table in allowed
                and (database=="main" or (database is None and column==""))
                and (column in allowed[table] or column=="")):
            return sqlite3.SQLITE_OK
        if op == sqlite3.SQLITE_FUNCTION and column in (
                "count","sum","min","max","coalesce","ifnull","nullif","iif"):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    db.set_authorizer(authorize)


def bounded(db, operation, limit):
    deadline = monotonic() + limit
    db.set_progress_handler(lambda: int(monotonic() >= deadline), 500)
    # Backstop for native operations that do not yield progress callbacks.
    watchdog = threading.Timer(limit, os._exit, args=(3,))
    watchdog.daemon = True
    watchdog.start()
    try:
        try:
            result = operation()
        except sqlite3.Error:
            if monotonic() >= deadline:
                raise TimeoutError() from None
            raise
        if monotonic() >= deadline:
            raise TimeoutError()
        return result
    finally:
        watchdog.cancel()
        db.set_progress_handler(None, 0)


def experiment(case, columns, seconds, row_limit, size_limit):
    path = Path("trial.db").resolve()
    data = list(rows(**case))
    db = sqlite3.connect(path, isolation_level=None)
    def execute(operation):
        return bounded(db, operation, seconds)
    try:
        start = perf_counter_ns()
        execute(lambda: db.execute(DDL))
        db.execute("BEGIN")
        execute(lambda: db.executemany("INSERT INTO events VALUES(?,?,?,?)", data))
        execute(db.commit)
        setup = perf_counter_ns()-start
        build = 0
        if columns:
            if not (1 <= len(columns) <= 3 and len(set(columns)) == len(columns)
                    and all(c in COLUMNS for c in columns)):
                raise ValueError()
            names = ",".join('"' + c + '"' for c in columns)
            start = perf_counter_ns()
            execute(lambda: db.execute("CREATE INDEX trial_idx ON events("+names+")"))
            build = perf_counter_ns()-start
        metadata = execute(lambda: db.execute("PRAGMA index_info(trial_idx)").fetchall())
    finally:
        db.close()

    db = sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)
    try:
        restrict(db)
        plan = execute(lambda: [r[3] for r in db.execute("EXPLAIN QUERY PLAN "+QUERY)])

        def fetch():
            cur = db.execute(QUERY)
            result = []
            size = 0
            for row in cur:
                size += len(json.dumps(row).encode()) + 1
                if len(result) >= row_limit or size+1 > size_limit:
                    raise TimeoutError()
                result.append(row)
            return result, [c[0] for c in cur.description]

        result, names = execute(fetch)
        times = []
        for _ in range(5):
            def timed():
                start = perf_counter_ns()
                current = fetch()
                return current, perf_counter_ns()-start
            current, duration = execute(timed)
            if current != (result, names):
                raise ValueError()
            times.append(duration)
        return dict(plan=plan, rows=result, names=names, times=times, setup=setup,
                    build=build, columns=[r[2] for r in metadata])
    finally:
        db.close()


def scan_counts(db, query, roots):
    # Resolve cursor IDs via SQLite root pages rather than trusting aliases in EQP.
    # Only ordinary rowid tables in a fresh, index-free fixture are permitted.
    counts = dict.fromkeys(roots.values(),0)
    cursors = {}
    for _,op,p1,p2,p3,_,_,_ in db.execute("EXPLAIN "+query):
        if op == "OpenRead":
            if p3 != 0 or p2 not in roots:
                return None
            cursors[p1] = roots[p2]
        elif op in ("OpenEphemeral","OpenPseudo","SorterOpen","Close"):
            cursors.pop(p1,None)
        elif op in ("Rewind","Last","Count") and p1 in cursors:
            counts[cursors[p1]] += 1
        elif op in ("VOpen","OpenAutoindex","ReopenIdx","OpenDup"):
            return None
    return counts


def rewrite(case,query,seconds,row_limit,size_limit,columns):
    if columns or not query.lstrip().split() or query.lstrip().split()[0].upper() not in ("SELECT","WITH"):
        raise ValueError()
    if len(query.encode())>4096 or "\x00" in query:
        raise ValueError()
    path = Path("trial.db").resolve()
    data = generate(case)
    tables = TABLES[case[0]]
    start = perf_counter_ns()
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA hard_heap_limit=67108864")
        for table,ddl in tables.items():
            db.execute(f"CREATE TABLE {table}({ddl})")
            slots = ",".join("?" for _ in ddl.split(","))
            bounded(db,lambda: db.executemany(f"INSERT INTO {table} VALUES({slots})",data[table]),seconds)
        db.commit()
        roots = dict(db.execute("SELECT rootpage,name FROM sqlite_schema WHERE type='table'"))
    finally:
        db.close()
    setup = perf_counter_ns()-start
    db = sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
    try:
        db.execute("PRAGMA automatic_index=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("PRAGMA trusted_schema=OFF")
        restrict(db,{t:tuple(f.split()[0] for f in ddl.split(",")) for t,ddl in tables.items()})
        try:
            plan = bounded(db,lambda:[r[3] for r in db.execute("EXPLAIN QUERY PLAN "+query)],seconds)
            scans = bounded(db,lambda:scan_counts(db,query,roots),seconds)
        except sqlite3.OperationalError as exc:
            repairable = ("syntax error","incomplete input","no such column:",
                          "ambiguous column name:","misuse of aggregate")
            if (getattr(exc,"sqlite_errorcode",None)==sqlite3.SQLITE_ERROR
                    and any(label in str(exc) for label in repairable)):
                return {"syntax":True}
            raise

        def fetch():
            start = perf_counter_ns()
            cur = db.execute(query)
            names = [c[0] for c in cur.description]
            result = []
            size = 1
            overflow = False
            # Only retain a possible complete answer. Still fetch and bound every row.
            maximum = len(next(iter(data.values())))
            for n,row in enumerate(cur,1):
                if n>row_limit:
                    raise TimeoutError()
                if any(isinstance(v,bytes) for v in row):
                    raise ValueError()
                size += len(json.dumps(row).encode())+1
                if size>size_limit:
                    raise TimeoutError()
                if n>maximum or size>49152:
                    overflow = True
                else:
                    result.append(row)
            return (result,names,overflow),perf_counter_ns()-start

        sample,_ = bounded(db,fetch,seconds)
        times = []
        for _ in range(5):
            current,elapsed = bounded(db,fetch,seconds)
            if current!=sample:
                raise ValueError()
            times.append(elapsed)
        return dict(rows=sample[0],names=sample[1],overflow=sample[2],setup=setup,
                    plan=plan,scans=scans,times=times)
    finally:
        db.close()


def run_worker(case, index, budget, *, query=None):
    from ..application.budget import Exhausted
    from ..domain.records import require
    limits = budget.limits
    payload = dict(case=case,columns=index.columns if index else [],
                   seconds=limits.sql_seconds,row_limit=limits.rows,size_limit=limits.size)
    if query is not None:
        payload["query"] = query
    request = json.dumps(payload)
    env = {k: os.environ[k] for k in ("SystemRoot","WINDIR") if k in os.environ}
    with tempfile.TemporaryDirectory() as tmp:
        try:
            proc = subprocess.run([sys.executable, "-E", "-s", str(Path(__file__).resolve())],
                                  cwd=tmp, input=request.encode(), capture_output=True,
                                  env=env, timeout=budget.check(), shell=False)
        except subprocess.TimeoutExpired:
            raise Exhausted() from None
        if proc.returncode == 3:
            raise Exhausted()
        require(proc.returncode == 0 and len(proc.stdout) <= 65536)
        result = json.loads(proc.stdout)
    budget.check()
    return result


if __name__ == "__main__":
    try:
        payload = json.loads(sys.stdin.buffer.read(32768))
        target = rewrite if "query" in payload else experiment
        print(json.dumps(target(**payload)))
    except TimeoutError:
        sys.exit(3)
    except Exception:
        sys.exit(1)
