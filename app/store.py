import os
import random
import re
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

ROOT = Path(os.getenv("REVIEW_HOME", ".data")).resolve()
DATABASE_URL = (
    os.getenv("FOLIO_DATABASE_URL")
    or dotenv_values(".env", interpolate=False).get("FOLIO_DATABASE_URL")
    or "dbname=kunj_folio_assigement"
)
VERSION = 2
ATTEMPTS = 3
RETRY_SECONDS = float(os.getenv("FOLIO_RETRY_SECONDS", "5"))
SHEET = """select s.*, f.path, f.digest, f.name as source_name
    from sheets s join files f on f.id=s.file """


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


def ensure_database():
    """Create the configured database on first launch. Never touch an existing one."""
    try:
        psycopg.connect(DATABASE_URL, connect_timeout=5).close()
        return
    except psycopg.OperationalError:
        name = conninfo_to_dict(DATABASE_URL).get("dbname")
        if not name:
            raise
        server = make_conninfo(DATABASE_URL, dbname="postgres", connect_timeout=5)
        with psycopg.connect(server, autocommit=True) as d:
            if d.execute(
                "select 1 from pg_database where datname=%s", (name,)
            ).fetchone():
                raise
            try:
                d.execute(sql.SQL("create database {}").format(sql.Identifier(name)))
            except psycopg.errors.InsufficientPrivilege as exc:
                raise RuntimeError(
                    f"Database {name} is missing and this PostgreSQL user cannot create it. Create it with createdb or allow the user to create databases."
                ) from exc


def init():
    ensure_database()
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as d:
        seen = d.execute(
            "select to_regclass('revisions') is not null as data, to_regclass('meta') is not null as meta"
        ).fetchone()
        if seen["data"] and not (
            seen["meta"]
            and d.execute("select 1 from meta where version=%s", (VERSION,)).fetchone()
        ):
            raise RuntimeError(
                "This database holds an older Folio layout. Create an empty database and set FOLIO_DATABASE_URL."
            )
        d.execute(Path(__file__).with_name("schema.sql").read_text())
        d.execute("insert into meta values(%s) on conflict do nothing", (VERSION,))
        d.execute("delete from cache where at < now() - interval '30 days'")


def recover():
    """Run once at launch. Anything still marked running belonged to a process that is gone."""
    with db() as d:
        d.execute(
            "update attempts set finished=now(),outcome='lost' where finished is null"
        )
        return d.execute(
            "update jobs set state='queued',lease=0 where state='running'"
        ).rowcount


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
        lost = d.execute(
            """with lost as (select id from jobs where state='running' and lease<%s
                for update skip locked)
            update jobs j set lease=0,error='Worker interrupted',
                state=case when j.attempt>=%s then 'failed' else 'queued' end
            from lost where j.id=lost.id returning j.id""",
            (now, ATTEMPTS),
        ).fetchall()
        for r in lost:
            d.execute(
                "update attempts set finished=now(),outcome='lost' where job=%s and finished is null",
                (r["id"],),
            )
        r = d.execute(
            """select j.*,f.path,s.page from jobs j join sheets s on s.id=j.sheet
            join files f on f.id=s.file where j.state='queued' and j.retry_at<=%s
            order by j.id limit 1 for update of j skip locked""",
            (now,),
        ).fetchone()
        if not r:
            return
        lease = now + 300
        attempt = r["attempt"] + 1
        d.execute(
            "update jobs set state='running',lease=%s,attempt=%s where id=%s",
            (lease, attempt, r["id"]),
        )
        d.execute("insert into attempts(job,n) values(%s,%s)", (r["id"], attempt))
        return dict(r) | {
            "lease": lease,
            "attempt": attempt,
            "path": str(ROOT / r["path"]),
        }


def sheet(d, s):
    r = d.execute(SHEET + "where s.id=%s", (s,)).fetchone()
    return r and r | {"path": str(ROOT / r["path"])}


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
            Jsonb(list(r["box"])),
            v,
            v,
            r["method"],
            parent,
            int(r.get("flag", 0)),
        ),
    ).fetchone()["id"]
    if r["kind"] == "bom":
        part(d, i, r["fields"], r.get("extra"))
    if r["kind"] == "callout":
        callout(d, i, r["fields"]["text"], r.get("detail"))
    for box in r.get("anchors", []):
        anchor(d, i, s, box)
    return i


def anchor(d, record, sheet, box):
    """Keep one more source region for a record. The database rejects another revision."""
    if not valid_box(box):
        raise ValueError("Invalid evidence coordinates")
    d.execute(
        "insert into anchors(record,sheet,box) values(%s,%s,%s) on conflict do nothing",
        (record, sheet, Jsonb(list(box))),
    )


def part(d, i, f, extra=None):
    raw = f["qty"].strip()
    m = re.fullmatch(
        r"([+-]?[0-9]+(?:[.][0-9]+)?)\s*(?:EA|EACH|PCS?|OFF|X)?[.]?", raw, re.IGNORECASE
    )
    qty = m and m[1]
    d.execute(
        """insert into parts(record,item,name,qty,material,part_number,extra)
        values(%s,%s,%s,%s,%s,%s,%s)
        on conflict(record) do update set item=excluded.item,name=excluded.name,
        qty=excluded.qty,material=excluded.material,
        part_number=coalesce(excluded.part_number,parts.part_number),
        extra=case when excluded.extra='{}' then parts.extra else excluded.extra end""",
        (
            i,
            f["item"],
            f["name"],
            qty,
            f["material"],
            (extra or {}).get("part_number"),
            Jsonb(extra or {}),
        ),
    )


def callout(d, i, text, detail=None):
    """Store the parsed dimension or tolerance beside its text so it can be queried."""
    from . import extract

    v = detail or extract.classify(text)
    d.execute(
        """insert into callouts(record,type,nominal,upper,lower,unit,symbol)
        values(%s,%s,%s,%s,%s,%s,%s) on conflict(record) do update set
        type=case when callouts.type='balloon' and excluded.type='dimension'
            then 'balloon' else excluded.type end,
        nominal=excluded.nominal,upper=excluded.upper,lower=excluded.lower,
        unit=excluded.unit,symbol=excluded.symbol""",
        (
            i,
            v["type"],
            v.get("nominal"),
            v.get("upper"),
            v.get("lower"),
            v.get("unit"),
            v.get("symbol"),
        ),
    )


def relink(d, sheet):
    """Resolve after all rows are available. Ambiguous parents stay unresolved.

    A parent on the same sheet wins. Otherwise a unique one elsewhere in the revision
    is used, so a parts list continued on another sheet keeps its assembly.
    """
    parts = d.execute(
        """select p.record,p.item,r.sheet,coalesce(p.extra->>'table','') as tab
        from parts p join records r on r.id=p.record
        join sheets s on s.id=r.sheet
        where s.revision=(select revision from sheets where id=%s) order by p.record""",
        (sheet,),
    ).fetchall()
    local, anywhere = {}, {}
    for row in parts:
        local.setdefault((row["sheet"], row["tab"], row["item"]), []).append(
            row["record"]
        )
        anywhere.setdefault(row["item"], []).append(row["record"])
    d.execute(
        "update records set parent=null where parent is not null and id=any(%s)",
        ([row["record"] for row in parts],),
    )
    for row in parts:
        rec, item = row["record"], row["item"]
        prefix = item.rpartition(".")[0]
        ids = local.get((row["sheet"], row["tab"], prefix)) or anywhere.get(prefix, [])
        parent = ids[0] if prefix and len(ids) == 1 else None
        d.execute(
            "update records set parent=%s,flag=greatest(flag,%s) where id=%s",
            (parent, int(bool(prefix and not parent)), rec),
        )


def finish(job, rows, error=None):
    """Commit a sheet's records with its completion, or schedule the next try."""
    retry = bool(error) and job["attempt"] < ATTEMPTS
    state = "queued" if retry else "failed" if error else "done"
    wait = RETRY_SECONDS * 2 ** (job["attempt"] - 1) * (1 + random.random() / 4)
    with db() as d:
        updated = d.execute(
            """update jobs set state=%s,error=%s,lease=0,retry_at=%s
            where id=%s and state='running' and lease=%s and lease>%s""",
            (
                state,
                error,
                time.time() + wait if retry else 0,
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
        d.execute(
            "update attempts set finished=now(),outcome=%s,records=%s,error=%s where job=%s and finished is null",
            ("retry" if retry else state, len(rows), error, job["id"]),
        )
        if state == "done":
            request_suggestions(d, job["sheet"])
        return True


def records(d, s):
    return d.execute(
        """select r.*,
            (select to_jsonb(c)-'record' from callouts c where c.record=r.id) as detail,
            (select coalesce(jsonb_agg(jsonb_build_object('sheet',a.sheet,'box',a.box)
                order by a.id),'[]') from anchors a where a.record=r.id) as anchors
        from records r where r.sheet=%s order by r.id""",
        (s,),
    ).fetchall()


def request_suggestions(d, sheet=None, project=None):
    """Queue uncertain, unreviewed, small regions of opted-in projects for a cloud reading.

    At most 12 per sheet, so a noisy scan cannot spend the provider quota.
    """
    return d.execute(
        """insert into suggestions(record)
        select id from (
            select r.id, row_number() over (partition by r.sheet order by r.id) as n
            from records r join sheets s on s.id=r.sheet
            join revisions v on v.id=s.revision join projects p on p.name=v.project
            where p.assist and r.flag>0 and r.version=0
            and (%(sheet)s::bigint is null or r.sheet=%(sheet)s)
            and (%(project)s::text is null or p.name=%(project)s)
            and ((r.box->>2)::float8-(r.box->>0)::float8)
                *((r.box->>3)::float8-(r.box->>1)::float8) < 0.2
        ) picked where n<=12 on conflict do nothing""",
        {"sheet": sheet, "project": project},
    ).rowcount


def claim_suggestion():
    """Take one due request and hide it for two minutes while the call is in flight."""
    with db() as d:
        now = time.time()
        r = d.execute(
            """select g.record,g.calls,r.box,r.sheet from suggestions g
            join records r on r.id=g.record where g.state='waiting' and g.retry_at<=%s
            order by g.retry_at,g.record limit 1 for update of g skip locked""",
            (now,),
        ).fetchone()
        if r:
            d.execute(
                "update suggestions set retry_at=%s where record=%s",
                (now + 120, r["record"]),
            )
            return sheet(d, r["sheet"]) | r


def count_call(record):
    """Commit before the request leaves, so a timed-out call is still counted."""
    with db() as d:
        d.execute(
            "update suggestions set calls=calls+1,updated=now() where record=%s",
            (record,),
        )


def suggestion(record, model, text=None, wait=None, error=None):
    """Save a reading, a later retry time or a final failure for one record."""
    with db() as d:
        d.execute(
            """insert into suggestions(record,state,text,error,model,retry_at)
            values(%(r)s,%(state)s,%(text)s,%(error)s,%(model)s,%(at)s)
            on conflict(record) do update set state=excluded.state,text=excluded.text,
            error=excluded.error,model=excluded.model,retry_at=excluded.retry_at,updated=now()""",
            {
                "r": record,
                "state": "done"
                if text
                else "waiting"
                if wait is not None
                else "failed",
                "text": text,
                "error": error,
                "model": model,
                "at": time.time() + (wait or 0),
            },
        )


def cached(key, compute):
    with db() as d:
        r = d.execute("select value from cache where key=%s", (key,)).fetchone()
        if r:
            return r["value"]
    v = compute()
    with db() as d:
        d.execute(
            "insert into cache(key,value) values(%s,%s) on conflict(key) do update set value=excluded.value,at=now()",
            (key, Jsonb(v)),
        )
    return v
