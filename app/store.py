import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(os.getenv("REVIEW_HOME", ".data")).resolve()


@contextmanager
def db():
    d = sqlite3.connect(ROOT / "review.sqlite", timeout=20)
    d.row_factory = sqlite3.Row
    d.execute("pragma foreign_keys=ON")
    try:
        with d:
            yield d
    finally:
        d.close()


def init():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as d:
        d.execute("pragma journal_mode=WAL")
        d.executescript(Path(__file__).with_name("schema.sql").read_text())


def claim():
    with db() as d:
        d.execute("begin immediate")
        now = time.time()
        d.execute(
            "update jobs set state='failed',error='Worker interrupted' where state='running' and lease<? and attempt>=3",
            (now,),
        )
        r = d.execute(
            "select j.*,s.path,s.page from jobs j join sheets s on s.id=j.sheet where j.state in ('queued','running') and j.lease<? order by j.id limit 1",
            (now,),
        ).fetchone()
        if not r:
            return
        lease = now + 300
        d.execute(
            "update jobs set state='running',lease=?,attempt=attempt+1 where id=?",
            (lease, r["id"]),
        )
        return dict(r) | {"lease": lease}


def add(d, s, r, parent=None):
    v = json.dumps(r["fields"])
    i = d.execute(
        "insert into records(sheet,kind,box,original,fields,method,parent,flag) values(?,?,?,?,?,?,?,?)",
        (
            s,
            r["kind"],
            json.dumps(r["box"]),
            v,
            v,
            r["method"],
            parent,
            r.get("flag", 0),
        ),
    ).lastrowid
    if r["kind"] == "bom":
        part(d, i, r["fields"])
    return i


def part(d, i, f):
    d.execute(
        "insert or replace into parts values(?,?,?,?,?)",
        (i, f["item"], f["name"], f["qty"], f["material"]),
    )


def finish(job, rows, error=None):
    with db() as d:
        updated = d.execute(
            "update jobs set state=?,error=?,lease=0 where id=? and state='running' and lease=? and lease>?",
            (
                "failed" if error else "done",
                error,
                job["id"],
                job["lease"],
                time.time(),
            ),
        )
        if not updated.rowcount:
            return False
        parents = {}
        for r in rows:
            item = r["fields"].get("item", "")
            pid = parents.get(item.rpartition(".")[0]) if "." in item else None
            if "." in item and not pid:
                r["flag"] = True
            i = add(d, job["sheet"], r, pid)
            if item:
                parents[item] = i
        return True


def records(d, s):
    return [
        dict(r) | {k: json.loads(r[k]) for k in ("box", "fields", "original")}
        for r in d.execute("select * from records where sheet=? order by id", (s,))
    ]


def cached(key, compute):
    with db() as d:
        r = d.execute("select value from cache where key=?", (key,)).fetchone()
        if r:
            return json.loads(r[0])
    v = compute()
    with db() as d:
        d.execute("insert or replace into cache values(?,?)", (key, json.dumps(v)))
    return v
