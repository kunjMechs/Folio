import os
import re
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

ROOT = Path(os.getenv("REVIEW_HOME", ".data")).resolve()
DATABASE_URL = (
    os.getenv("FOLIO_DATABASE_URL")
    or dotenv_values(".env", interpolate=False).get("FOLIO_DATABASE_URL")
    or "dbname=folio"
)


@contextmanager
def db():
    schema = os.getenv("FOLIO_TEST_SCHEMA", "public")
    if schema != "public" and not re.fullmatch(r"folio_test_[0-9a-f]{32}", schema):
        raise ValueError("Invalid temporary workspace")
    with psycopg.connect(
        DATABASE_URL,
        connect_timeout=5,
        application_name="folio",
        options=f"-c search_path={schema} -c timezone=UTC -c lock_timeout=5000",
        row_factory=dict_row,
    ) as d:
        yield d


def init():
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as d:
        d.execute(Path(__file__).with_name("schema.sql").read_text())


@contextmanager
def temporary_workspace():
    """Give a test process, including its extraction children, a private schema."""
    global ROOT
    previous = ROOT
    schema = "folio_test_" + uuid4().hex
    old = {k: os.getenv(k) for k in ("FOLIO_TEST_SCHEMA", "REVIEW_HOME")}
    identifier = sql.Identifier(schema)
    with TemporaryDirectory() as folder:
        with db() as d:
            d.execute(sql.SQL("CREATE SCHEMA {}").format(identifier))
        try:
            ROOT = Path(folder)
            os.environ.update(FOLIO_TEST_SCHEMA=schema, REVIEW_HOME=folder)
            init()
            yield ROOT
        finally:
            ROOT = previous
            for key, value in old.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
            with db() as d:
                d.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(identifier))


def claim():
    with db() as d:
        now = time.time()
        d.execute(
            "update jobs set state='failed',error='Worker interrupted' where state='running' and lease<%s and attempt>=3",
            (now,),
        )
        r = d.execute(
            "select j.*,s.path,s.page from jobs j join sheets s on s.id=j.sheet where j.state in ('queued','running') and j.lease<%s order by j.id limit 1 for update of j skip locked",
            (now,),
        ).fetchone()
        if not r:
            return
        lease = now + 300
        d.execute(
            "update jobs set state='running',lease=%s,attempt=attempt+1 where id=%s",
            (lease, r["id"]),
        )
        return dict(r) | {"lease": lease}


def valid_box(box):
    return len(box) == 4 and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1


def add(d, s, r, parent=None):
    if not valid_box(r["box"]):
        raise ValueError("Invalid evidence coordinates")
    v = Jsonb(r["fields"])
    i = d.execute(
        "insert into records(sheet,kind,box,original,fields,method,parent,flag) values(%s,%s,%s,%s,%s,%s,%s,%s) returning id",
        (
            s,
            r["kind"],
            Jsonb(r["box"]),
            v,
            v,
            r["method"],
            parent,
            int(r.get("flag", 0)),
        ),
    ).fetchone()["id"]
    if r["kind"] == "bom":
        part(d, i, r["fields"])
    return i


def part(d, i, f):
    # Keep nonnumeric OCR strings in records.fields, never coerce them to zero.
    raw = f["qty"].strip()
    qty = raw if re.fullmatch(r"[+-]?[0-9]+(?:[.][0-9]+)?", raw) else None
    d.execute(
        """insert into parts(record,item,name,qty,material) values(%s,%s,%s,%s,%s)
        on conflict(record) do update set item=excluded.item,name=excluded.name,
        qty=excluded.qty,material=excluded.material""",
        (i, f["item"], f["name"], qty, f["material"]),
    )


def relink(d, sheet):
    """Resolve after all rows are available. Ambiguous parents stay unresolved."""
    parts = d.execute(
        "select p.record,p.item from parts p join records r on r.id=p.record where r.sheet=%s",
        (sheet,),
    ).fetchall()
    groups = {}
    for row in parts:
        rec, item = row["record"], row["item"]
        groups.setdefault(item, []).append(rec)
    for row in parts:
        rec, item = row["record"], row["item"]
        prefix = item.rpartition(".")[0]
        ids = groups.get(prefix, []) if prefix else []
        parent = ids[0] if len(ids) == 1 else None
        d.execute(
            "update records set parent=%s,flag=greatest(flag,%s) where id=%s",
            (parent, int(bool(prefix and not parent)), rec),
        )


def finish(job, rows, error=None):
    with db() as d:
        updated = d.execute(
            "update jobs set state=%s,error=%s,lease=0 where id=%s and state='running' and lease=%s and lease>%s",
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
        for r in rows:
            add(d, job["sheet"], r)
        relink(d, job["sheet"])
        return True


def records(d, s):
    return d.execute(
        "select * from records where sheet=%s order by id", (s,)
    ).fetchall()


def cached(key, compute):
    with db() as d:
        r = d.execute("select value from cache where key=%s", (key,)).fetchone()
        if r:
            return r["value"]
    v = compute()
    with db() as d:
        d.execute(
            "insert into cache values(%s,%s) on conflict(key) do update set value=excluded.value",
            (key, Jsonb(v)),
        )
    return v
