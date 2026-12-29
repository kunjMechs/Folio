import csv
import hashlib
import io
import itertools
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import httpx
from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import errors
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import compare, drawing, report, store, vision

app = FastAPI(title="Folio • Drawing review")


app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def local_only(req: Request, call_next):
    origin = req.headers.get("origin")
    if origin and origin != str(req.base_url).rstrip("/"):
        return Response(status_code=403)
    path = req.url.path
    public = path in ("/", "/api/login") or path.startswith("/assets/")
    end, account = SESSIONS.get(req.cookies.get("folio_session", ""), (0, None))
    signed = end > time.time()
    req.state.account = account
    if not public and not signed:
        return JSONResponse({"detail": "Sign in to continue."}, 401)
    return await call_next(req)


def accounts():
    raw = os.getenv("FOLIO_USERS") or dotenv_values(".env", interpolate=False).get(
        "FOLIO_USERS"
    )
    if not raw:
        return {"admin@localhost": secrets.token_urlsafe(12)}, True
    users = {}
    for pair in raw.split(","):
        email, _, password = pair.strip().partition(":")
        if not email or not password:
            raise RuntimeError("Write FOLIO_USERS as email:password, email:password")
        users[email.strip().lower()] = password
    return users, False


USERS, GENERATED = accounts()
ADMIN = dict(zip(("email", "password"), next(iter(USERS.items())), strict=True))
SESSION_SECONDS = 7 * 86400
SESSIONS = {}
FAILED = {}


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


@app.post("/api/login")
def login(body: Login, req: Request, reply: Response):
    """Check the login and open a session. Five wrong tries pause that address for 5 minutes."""
    now = time.time()
    host = req.client.host if req.client else ""
    for key in [k for k, tries in FAILED.items() if tries[-1] < now - 300]:
        del FAILED[key]
    if len(FAILED.get(host, [])) >= 5:
        raise HTTPException(429, "Too many tries. Wait 5 minutes, then try again.")
    email = body.email.strip().lower()
    known = USERS.get(email, "")
    right = secrets.compare_digest(body.password.encode(), known.encode())
    if not (known and right):
        FAILED.setdefault(host, []).append(now)
        raise HTTPException(401, "Email or password is incorrect.")
    FAILED.pop(host, None)
    for key in [k for k, (end, _) in SESSIONS.items() if end < now]:
        del SESSIONS[key]
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = (now + SESSION_SECONDS, email)
    reply.set_cookie(
        "folio_session",
        token,
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="strict",
        secure=req.url.scheme == "https",
    )
    return {"email": email}


@app.get("/api/session")
def session(req: Request):
    return {"email": req.state.account}


class Reviewed(BaseModel):
    model_config = {"str_strip_whitespace": True}
    reviewer: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)


def require(v, msg="Not found", status=404):
    if not v:
        raise HTTPException(status, msg)
    return v


CAD = (".dxf", ".step", ".stp")
FORMATS = (".pdf", ".svg", ".png", ".jpeg", ".jpg", ".tif", ".tiff", *CAD)


def prepare(folder, inputs):
    folder.mkdir()
    total = 0
    pages = []
    for n, (name, f) in enumerate(inputs):
        suffix = Path(name).suffix.lower()
        require(
            suffix in FORMATS,
            "Use PDF, SVG, DXF, PNG, JPEG, TIFF or STEP. Save DWG drawings as DXF first.",
            422,
        )
        path = folder / (str(n) + suffix)
        digest = hashlib.sha256()
        with path.open("wb") as out:
            while chunk := f.read(1024**2):
                total += len(chunk)
                require(total <= 100000000, "Package exceeds 100 MB", 413)
                digest.update(chunk)
                out.write(chunk)
        size = path.stat().st_size
        require(size, "Empty file. Choose a drawing that has content.", 422)
        if suffix == ".svg":
            path = drawing.svg_to_pdf(path)
        elif suffix in CAD:
            path = drawing.cad_to_pdf(path, Path(name).name)
        parts = drawing.split(path)
        for k, part in enumerate(parts):
            label = Path(name).name + (f" · frame {k + 1}" if len(parts) > 1 else "")
            for idx, (w, h) in enumerate(drawing.inspect(part)):
                require(
                    0.08 < w / h < 12 and len(pages) < 50,
                    "Check aspect ratio and 50-sheet limit",
                    422,
                )
                pages.append(
                    (
                        label,
                        str(part.relative_to(store.ROOT)),
                        digest.hexdigest(),
                        size,
                        idx,
                        w,
                        h,
                    )
                )
    require(pages, "Empty upload", 422)
    return pages


def ingest(project, inputs, second=None):
    require(
        project.strip() and project not in (".", "..") and len(project) <= 150,
        "Use a project name of 1–150 characters.",
        422,
    )
    folder = store.ROOT / uuid.uuid4().hex
    folder.mkdir()
    try:
        batches = [prepare(folder / "A", inputs)]
        if second:
            batches.append(prepare(folder / "B", second))
        ids = []
        with store.db() as d:
            d.execute(
                "insert into projects(name) values(%s) on conflict do nothing",
                (project,),
            )
            d.execute("select 1 from projects where name=%s for update", (project,))
            for pages in batches:
                n = d.execute(
                    "select count(*) as n from revisions where project=%s", (project,)
                ).fetchone()["n"]
                i = d.execute(
                    "insert into revisions(project,name,label) values(%s,%s,%s) returning id",
                    (project, pages[0][0], chr(65 + n) if n < 26 else f"R{n + 1}"),
                ).fetchone()["id"]
                files = {}
                for name, path, digest, size, page, w, h in pages:
                    if path not in files:
                        files[path] = d.execute(
                            "insert into files(revision,name,path,digest,bytes) values(%s,%s,%s,%s,%s) returning id",
                            (i, name, path, digest, size),
                        ).fetchone()["id"]
                    s = d.execute(
                        "insert into sheets(revision,file,page,w,h) values(%s,%s,%s,%s,%s) returning id",
                        (i, files[path], page, w, h),
                    ).fetchone()["id"]
                    d.execute("insert into jobs(sheet) values(%s)", (s,))
                ids.append(i)
            same = d.execute(
                """select distinct n.name,v.label from files n join files o on o.digest=n.digest
                join revisions v on v.id=o.revision
                where n.revision=any(%s) and o.revision<>n.revision and v.project=%s
                order by n.name,v.label""",
                (ids, project),
            ).fetchall()
        return {
            "revision_id": ids[0],
            "run_id": ids[0],
            "revision_ids": ids,
            "notices": [
                f"{r['name']} is byte-identical to a file in revision {r['label']}."
                for r in same
            ],
        }
    except Exception as e:
        shutil.rmtree(folder, ignore_errors=True)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(
            422, "Cannot read drawing. Check file integrity, type and encryption."
        ) from e


@app.post("/api/projects/{project}/revisions", status_code=202)
def upload(
    project: str, files: list[UploadFile], second: list[UploadFile] | None = None
):
    return ingest(
        project,
        [(x.filename, x.file) for x in files],
        [(x.filename, x.file) for x in second or []],
    )


@app.get("/api/health")
def health():
    """Share availability and aggregate progress without paths, keys or part data."""
    try:
        result = subprocess.run(
            ["tesseract", "--list-langs"], capture_output=True, timeout=4, check=True
        )
        ocr = b"eng" in result.stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        ocr = False
    with store.db() as d:
        jobs = {
            r["state"]: r["n"]
            for r in d.execute("select state,count(*) as n from jobs group by state")
        }
    return {
        "database": "postgresql",
        "ocr": ocr,
        "jobs": jobs,
        "vision_configured": bool(vision.configuration()[0]),
    }


@app.get("/api/projects")
def projects():
    with store.db() as d:
        return [
            r["project"]
            for r in d.execute(
                """select p.name as project from projects p left join revisions r
                on r.project=p.name group by p.name order by max(r.id) desc nulls last"""
            )
        ]


@app.post("/api/demo/{project}")
def demo(project: str):
    with (
        open("samples/Fixture-A.pdf", "rb") as first,
        open("samples/Fixture-B.pdf", "rb") as second,
    ):
        ingest(project, [("Fixture-A.pdf", first)], [("Fixture-B.pdf", second)])
    return project


@app.get("/api/projects/{project}")
def project_data(project: str):
    with store.db() as d:
        require(
            d.execute("select 1 from projects where name=%s", (project,)).fetchone()
        )
        rev = [
            dict(r)
            for r in d.execute(
                "select id,project,name,label,to_char(created, 'YYYY-MM-DD HH24:MI:SS') as created from revisions where project=%s order by id",
                (project,),
            )
        ]
        rows = d.execute(
            """select s.id,s.revision,s.page,s.w,s.h,f.digest,f.path,f.name as source_name,
            j.state,j.error,j.attempt,greatest(0,j.retry_at-extract(epoch from now())) as retry_in
            from sheets s join files f on f.id=s.file join jobs j on s.id=j.sheet
            join revisions r on s.revision=r.id where r.project=%s order by s.id""",
            (project,),
        )
        sheets = [
            {k: v for k, v in r.items() if k != "path"}
            | {
                "model": (store.ROOT / r["path"]).with_suffix(".json").is_file(),
                "records": store.records(d, r["id"]),
            }
            for r in rows
        ]
        logs = [
            dict(r)
            for r in d.execute(
                """select h.id,h.record,h.old::text,h.new::text,h.reviewer,h.account,h.reason,h.action,
                to_char(h.at, 'YYYY-MM-DD HH24:MI:SS') as at,s.id as sheet,s.revision,s.page,
                f.name as source_name,h.box
                from history h join records c on c.id=h.record join sheets s on s.id=c.sheet
                join files f on f.id=s.file join revisions r on r.id=s.revision
                where r.project=%s order by h.id desc""",
                (project,),
            )
        ]
        hints = d.execute(
            """select g.record,g.state,g.text,g.calls,g.error,g.model from suggestions g
            join records c on c.id=g.record join sheets s on s.id=c.sheet
            join revisions r on r.id=s.revision where r.project=%s order by g.record""",
            (project,),
        ).fetchall()
        opted = d.execute(
            "select assist from projects where name=%s", (project,)
        ).fetchone()
    return {
        "revisions": rev,
        "sheets": sheets,
        "history": logs,
        "suggestions": hints,
        "assist": bool(opted and opted["assist"]),
    }


@app.get("/api/projects/{project}/bom")
def bom(project: str, q: str = "", under: int = 0):
    """Each part occurrence with its assembly path and source location.

    `q` matches name, material, exact item or exact quantity. `under` keeps one record's descendants.
    """
    with store.db() as d:
        require(
            d.execute("select 1 from projects where name=%s", (project,)).fetchone()
        )
        return d.execute(
            """with recursive tree as (
                select r.id, array[r.id] as chain, array[p.item] as path
                from records r join parts p on p.record=r.id
                join sheets s on s.id=r.sheet join revisions v on v.id=s.revision
                where v.project=%(project)s and r.parent is null
                union all
                select r.id, t.chain||r.id, t.path||p.item
                from records r join parts p on p.record=r.id join tree t on r.parent=t.id
            )
            select r.id as record, r.parent, t.path, cardinality(t.chain)-1 as depth,
                p.item, p.name, p.qty, r.fields->>'qty' as qty_text, p.material, p.part_number, p.extra,
                f.name as file, s.revision, s.id as sheet, s.page+1 as page, r.box,
                r.method, r.version>0 as edited
            from tree t join records r on r.id=t.id join parts p on p.record=t.id
            join sheets s on s.id=r.sheet join files f on f.id=s.file
            where (%(q)s='' or p.item=%(q)s or p.qty::text=%(q)s
                    or strpos(lower(p.name),lower(%(q)s))>0
                    or strpos(lower(p.material),lower(%(q)s))>0)
                and (%(under)s=0 or (%(under)s=any(t.chain) and t.id<>%(under)s))
            order by s.revision, s.id, t.chain""",
            {"project": project, "q": q.strip(), "under": under},
        ).fetchall()


@app.delete("/api/projects/{project}", status_code=204)
def delete_project(project: str):
    """Remove a project's revisions, records, jobs, history and stored source files."""
    with store.db() as d:
        gone = d.execute(
            "select f.path,f.digest from files f join revisions v on v.id=f.revision where v.project=%s",
            (project,),
        ).fetchall()
        require(d.execute("delete from projects where name=%s", (project,)).rowcount)
        d.execute(
            """delete from cache c using unnest(%s::text[]) as x(digest)
            where strpos(c.key,x.digest)>0
            and not exists (select 1 from files f where f.digest=x.digest)""",
            ([r["digest"] for r in gone],),
        )
    for folder in {Path(r["path"]).parts[0] for r in gone}:
        shutil.rmtree(store.ROOT / folder, ignore_errors=True)


@app.post("/api/retry/{s}")
def retry(s: int):
    with store.db() as d:
        require(
            d.execute(
                "update jobs set state='queued',attempt=0,error=NULL,retry_at=0 where sheet=%s and state='failed'",
                (s,),
            ).rowcount
        )


def sheet(s):
    with store.db() as d:
        return require(store.sheet(d, s))


@app.get("/api/image/{s}")
def image(s: int, width: int = 1600):
    r = sheet(s)
    return Response(
        drawing.png(drawing.render(r["path"], r["page"], min(5000, max(100, width)))),
        media_type="image/png",
    )


class Review(BaseModel):
    model_config = {"str_strip_whitespace": True}
    fields: dict[str, str]
    reviewer: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)


class Edit(Review):
    version: int


class Annotation(Review):
    box: tuple[float, float, float, float]
    kind: str


@app.post("/api/sheets/{sid}/records", status_code=201)
def annotate(sid: int, e: Annotation, req: Request):
    """Preserve a missed observation as manually supplied evidence."""
    keys = set(e.fields)
    require(store.valid_box(e.box), "Select a region within the sheet.", 422)
    require(
        (
            e.kind == "bom"
            and keys == {"item", "name", "material", "qty"}
            and e.fields["name"]
        )
        or (e.kind == "callout" and keys == {"text"})
        or (
            e.kind == "title"
            and len(keys) == 1
            and keys
            <= {
                "part",
                "revision",
                "material",
                "scale",
                "units",
                "author",
                "date",
                "sheet",
                "drawing",
            }
        ),
        "Select a valid field type.",
        422,
    )
    require(
        any(e.fields.values()) and all(len(v) <= 1000 for v in e.fields.values()),
        "Enter a value.",
        422,
    )
    with store.db() as d:
        job = require(
            d.execute(
                "select state from jobs where sheet=%s for update", (sid,)
            ).fetchone()
        )
        require(job["state"] == "done", "Wait for extraction to finish.", 409)
        require(
            not any(
                r["fields"] == e.fields and r["box"] == list(e.box)
                for r in store.records(d, sid)
            ),
            "Already recorded.",
            409,
        )
        i = store.add(
            d,
            sid,
            {"kind": e.kind, "box": e.box, "method": "Manual", "fields": e.fields},
        )
        d.execute("update records set original='{}',version=1 where id=%s", (i,))
        if e.kind == "bom":
            store.relink(d, sid)
        d.execute(
            "insert into history(record,old,new,reviewer,reason,box,account) values(%s,%s,%s,%s,%s,%s,%s)",
            (
                i,
                Jsonb({}),
                Jsonb(e.fields),
                e.reviewer,
                e.reason,
                Jsonb(list(e.box)),
                req.state.account,
            ),
        )
    return {"id": i}


@app.patch("/api/records/{i}")
def edit(i: int, e: Edit, req: Request):
    with store.db() as d:
        require(
            d.execute(
                "select sheet from jobs where sheet=(select sheet from records where id=%s) for update",
                (i,),
            ).fetchone()
        )
        row = require(
            d.execute("select * from records where id=%s for update", (i,)).fetchone()
        )
        require(
            e.version == row["version"], "Record changed. Reload before editing.", 409
        )
        require(
            e.fields.keys() == row["fields"].keys()
            and all(len(v) <= 1000 for v in e.fields.values()),
            "Send every field of this record, each up to 1000 characters: "
            + ", ".join(row["fields"]),
            422,
        )
        require(
            e.fields != row["fields"] and any(e.fields.values()),
            "Change a value before saving.",
            422,
        )
        new = Jsonb(e.fields)
        d.execute(
            "update records set fields=%s,version=version+1,flag=0 where id=%s",
            (new, i),
        )
        if row["kind"] == "bom":
            store.part(d, i, e.fields)
            store.relink(d, row["sheet"])
        if row["kind"] == "callout":
            store.callout(d, i, e.fields["text"])
        d.execute(
            "insert into history(record,old,new,reviewer,reason,box,account) values(%s,%s,%s,%s,%s,%s,%s)",
            (
                i,
                Jsonb(row["fields"]),
                new,
                e.reviewer,
                e.reason,
                Jsonb(row["box"]),
                req.state.account,
            ),
        )
    return {"version": e.version + 1}


class Confirmation(Reviewed):
    version: int


@app.post("/api/records/{i}/confirm")
def confirm(i: int, e: Confirmation, req: Request):
    """Accept an uncertain reading as it stands. The value and its version stay; the check is logged."""
    with store.db() as d:
        row = require(
            d.execute("select * from records where id=%s for update", (i,)).fetchone()
        )
        require(
            e.version == row["version"],
            "Record changed. Reload before confirming.",
            409,
        )
        require(row["flag"], "This record is not waiting for review.", 409)
        d.execute("update records set flag=0 where id=%s", (i,))
        log(d, i, row["fields"], e, row["box"], "confirm", req.state.account)
    return {"flag": 0}


@app.get("/api/compare/{a}/{b}")
def diff(a: int, b: int, confirmed: bool = False):
    x, y = sheet(a), sheet(b)
    with store.db() as d:
        require(
            d.execute(
                """select count(distinct v.project)=1 as same from sheets s
                join revisions v on v.id=s.revision where s.id in (%s,%s)""",
                (a, b),
            ).fetchone()["same"],
            "Compare sheets of the same project.",
            422,
        )
        left, right = [store.records(d, i) for i in (a, b)]
        require(
            d.execute(
                "select count(*) as n from jobs where sheet in (%s,%s) and state='done'",
                (a, b),
            ).fetchone()["n"]
            == 2,
            "Sheets not ready",
            409,
        )
        confirmed = confirmed or bool(
            d.execute("select 1 from pairings where a=%s and b=%s", (a, b)).fetchone()
        )
        if not confirmed:

            def identity(s, rows):
                fields = {
                    k: v
                    for r in rows
                    if r["kind"] == "title"
                    for k, v in r["fields"].items()
                }
                label = fields.get("sheet")
                count = d.execute(
                    "select count(*) as n from records r join sheets s on s.id=r.sheet where s.revision=%s and r.fields->>'sheet'=%s",
                    (s["revision"], label),
                ).fetchone()["n"]
                return fields.get("part"), label, count

            first = identity(x, left)
            require(
                first == identity(y, right) and all(first[:2]) and first[2] == 1,
                "Verify part and sheet identifiers and confirm the pair.",
                409,
            )
    masks = [r["box"] for r in left + right if r["method"].endswith("OCR")]
    mask_id = hashlib.sha256(json.dumps(masks).encode()).hexdigest()
    key = f"diff7:{x['digest']}:{x['page']}:{y['digest']}:{y['page']}:{mask_id}"
    result = store.cached(key, lambda: compare.visual(x, y, masks))
    changes = compare.semantic(left, right, result.get("offset", (0, 0)))
    noise = []
    if result["aligned"]:
        changes, noise = compare.separate_ocr_noise(x, y, left + right, changes, result)
    return result | {"changes": changes, "ocr_discrepancies": noise}


class Pair(BaseModel):
    a: int
    b: int


@app.put("/api/pairings")
def confirm_pair(e: Pair):
    """Record that a reviewer checked two sheets belong together. Replaces earlier choices."""
    with store.db() as d:
        rows = d.execute(
            """select s.id,s.revision,v.project from sheets s join revisions v on v.id=s.revision
            where s.id in (%s,%s)""",
            (e.a, e.b),
        ).fetchall()
        require(
            len(rows) == 2
            and rows[0]["project"] == rows[1]["project"]
            and rows[0]["revision"] != rows[1]["revision"],
            "Choose one sheet from each of two revisions in the same project.",
            422,
        )
        e.a, e.b = [r["id"] for r in sorted(rows, key=lambda r: r["revision"])]
        d.execute(
            "delete from pairings where a in (%s,%s) or b in (%s,%s)", (e.a, e.b) * 2
        )
        d.execute("insert into pairings(a,b) values(%s,%s)", (e.a, e.b))
    return {"a": e.a, "b": e.b}


@app.delete("/api/pairings/{a}/{b}", status_code=204)
def unpair(a: int, b: int):
    with store.db() as d:
        require(d.execute("delete from pairings where a=%s and b=%s", (a, b)).rowcount)


def pair_sheets(d, a, b):
    """Reviewer choices first, then unique sheet numbers, then remaining order."""

    def side(revision):
        return d.execute(
            """select s.id,s.page,f.name as source_name,j.state,
                (select case when count(distinct r.fields->>'sheet')=1
                    then min(r.fields->>'sheet') end from records r
                 where r.sheet=s.id and r.kind='title' and r.fields ? 'sheet') as label
            from sheets s join files f on f.id=s.file join jobs j on j.sheet=s.id
            where s.revision=%s order by s.id""",
            (revision,),
        ).fetchall()

    left, right = side(a), side(b)
    require(left and right)
    pairs = [
        (x, y, "confirmed")
        for x in left
        for y in right
        if d.execute(
            "select 1 from pairings where a=%s and b=%s", (x["id"], y["id"])
        ).fetchone()
    ]

    def free(rows, i):
        return [r for r in rows if all(r is not p[i] for p in pairs)]

    for x in free(left, 0):
        same = [y for y in free(right, 1) if x["label"] and y["label"] == x["label"]]
        unique = sum(r["label"] == x["label"] for r in left) == 1
        if (
            unique
            and len(same) == 1
            and (sum(r["label"] == x["label"] for r in right) == 1)
        ):
            pairs.append((x, same[0], "sheet number"))
    pairs += [(x, y, "position") for x, y in zip(free(left, 0), free(right, 1))]
    return sorted(pairs, key=lambda p: p[0]["id"]), free(left, 0), free(right, 1)


@app.get("/api/revisions/{a}/{b}/changes")
def revision_changes(a: int, b: int):
    """Compare every sheet of two revisions and summarize what changed between them."""
    with store.db() as d:
        scope = d.execute(
            """select v.id,v.project,array_agg(f.digest order by f.digest) as files
            from revisions v join files f on f.revision=v.id where v.id in (%s,%s)
            group by v.id""",
            (a, b),
        ).fetchall()
        require(len(scope) == 2)
        require(
            scope[0]["project"] == scope[1]["project"],
            "Compare two revisions of the same project.",
            422,
        )
        pairs, removed, added = pair_sheets(d, a, b)
    out = []
    for x, y, basis in pairs:
        row = {"a": x["id"], "b": y["id"], "basis": basis, "label": x["label"]}
        if x["state"] != "done" or y["state"] != "done":
            status = "failed" if "failed" in (x["state"], y["state"]) else "processing"
            out.append(row | {"status": status})
            continue
        try:
            out.append(row | {"status": "compared"} | diff(x["id"], y["id"]))
        except HTTPException:
            out.append(row | {"status": "confirm"})
    compared = [p for p in out if p["status"] == "compared"]
    gone = [
        (p, c) for p in compared for c in p["changes"] if c["type"] == "Check removal"
    ]
    for p, c in gone:
        if c["kind"] != "bom":
            continue

        def key(change):
            return change["record"]["item"], change["record"]["name"].casefold()

        match = next(
            (
                (q, n)
                for q in compared
                if q is not p
                for n in q["changes"]
                if n["type"] == "Check addition"
                and n["kind"] == "bom"
                and key(n) == key(c)
            ),
            None,
        )
        if match:
            q, n = match
            q["changes"].remove(n)
            c.update(
                type="Moved to another sheet"
                if c["record"] == n["record"]
                else "Changed",
                new=n["new"],
                b=n["b"],
                b_sheet=q["b"],
            )
    summary = {}
    counted = set()
    for p in compared:
        for c in p["regions"] + p["changes"]:
            key = c.get("kind") in ("title", "bom") and (
                c["type"],
                c["kind"],
                c["field"],
                c["old"],
                c["new"],
            )
            c["repeat"] = bool(key and key in counted)
            if not c["repeat"]:
                summary[c["type"]] = summary.get(c["type"], 0) + 1
            counted.add(key)
    if added:
        summary["Sheet added"] = len(added)
    if removed:
        summary["Sheet removed"] = len(removed)
    return {
        "pairs": out,
        "added_sheets": [s["id"] for s in added],
        "removed_sheets": [s["id"] for s in removed],
        "summary": summary,
        "identical": scope[0]["files"] == scope[1]["files"],
        "complete": len(compared) == len(out) and all(p["aligned"] for p in compared),
    }


@app.get("/api/tiles/{s}/{z}/{x}/{y}")
def tile(s: int, z: int, x: int, y: int):
    r = sheet(s)
    require(0 <= z <= 6)
    n = 2**z
    require(0 <= x < n and 0 <= y < n)
    width = int(768 * n * min(1, r["w"] / r["h"]))
    box = (x / n, y / n, (x + 1) / n, (y + 1) / n)
    return Response(
        drawing.png(drawing.render(r["path"], r["page"], width, box)),
        media_type="image/png",
        headers={"Cache-Control": "private,max-age=3600"},
    )


@app.get("/api/crop/{i}")
def evidence(i: int):
    with store.db() as d:
        r = require(d.execute("select * from records where id=%s", (i,)).fetchone())
    return Response(
        drawing.evidence(sheet(r["sheet"]), r["box"]), media_type="image/png"
    )


@app.post("/api/vision/{i}")
def transcribe(i: int, response: Response):
    """Ask for one cloud reading now. A throttled request is queued for the worker."""
    key, model = vision.configuration()
    require(
        key and model,
        "Set GEMINI_API_KEY in the local .env file to enable optional cloud suggestions.",
        503,
    )
    with store.db() as d:
        r = require(d.execute("select * from records where id=%s", (i,)).fetchone())
    box = r["box"]
    require((box[2] - box[0]) * (box[3] - box[1]) < 0.20, "Region too large", 422)
    crop = evidence(i).body
    try:
        text = store.cached(
            "vision" + model + hashlib.sha256(crop).hexdigest(),
            lambda: vision.suggest(crop, key, model),
        )
    except vision.Busy as busy:
        store.suggestion(i, model, wait=busy.retry_after)
        response.status_code = 202
        return {"state": "waiting", "retry_in": busy.retry_after}
    except (
        httpx.HTTPError,
        ValueError,
        AttributeError,
        KeyError,
        IndexError,
        TypeError,
    ):
        raise HTTPException(503, "Vision unavailable. Verify manually or retry later.")
    store.suggestion(i, model, text=text)
    return {"state": "done", "text": text}


@app.get("/api/vision/{i}")
def suggestion(i: int):
    with store.db() as d:
        return require(
            d.execute(
                """select record,state,text,calls,error,model,
                greatest(0,retry_at-extract(epoch from now())) as retry_in
                from suggestions where record=%s""",
                (i,),
            ).fetchone()
        )


class Assist(BaseModel):
    enabled: bool


@app.put("/api/projects/{project}/assist")
def assist(project: str, e: Assist):
    """Opt a project in or out of cloud readings for its uncertain regions."""
    with store.db() as d:
        require(
            d.execute(
                "update projects set assist=%s where name=%s", (e.enabled, project)
            ).rowcount
        )
        queued = store.request_suggestions(d, project=project) if e.enabled else 0
        if not e.enabled:
            d.execute(
                """delete from suggestions g using records c, sheets s, revisions r
                where g.state='waiting' and c.id=g.record and s.id=c.sheet
                and r.id=s.revision and r.project=%s""",
                (project,),
            )
    return {"assist": e.enabled, "queued": queued}


class Region(Reviewed):
    sheet: int
    box: tuple[float, float, float, float]


@app.post("/api/records/{i}/anchors", status_code=201)
def add_anchor(i: int, e: Region, req: Request):
    """Attach one more source region, for evidence split across a sheet or sheets."""
    require(store.valid_box(e.box), "Select a region within the sheet.", 422)
    with store.db() as d:
        row = require(
            d.execute("select fields from records where id=%s", (i,)).fetchone()
        )
        try:
            store.anchor(d, i, e.sheet, e.box)
        except (errors.CheckViolation, errors.ForeignKeyViolation):
            raise HTTPException(
                422, "Evidence must come from a sheet of the same revision."
            )
        log(d, i, row["fields"], e, list(e.box), "source_added", req.state.account)


def log(d, record, fields, who, box, action, account):
    """Record a review step that leaves the value as it is."""
    same = Jsonb(fields)
    d.execute(
        "insert into history(record,old,new,reviewer,reason,box,action,account) values(%s,%s,%s,%s,%s,%s,%s,%s)",
        (record, same, same, who.reviewer, who.reason, Jsonb(box), action, account),
    )


@app.delete("/api/records/{i}/anchors/{n}")
def remove_anchor(i: int, n: int, e: Reviewed, req: Request):
    """Detach the n-th further source region, counted from zero in the order records list them."""
    with store.db() as d:
        gone = require(
            n >= 0
            and d.execute(
                """delete from anchors where id=(select id from anchors where record=%s
                order by id offset %s limit 1) returning box""",
                (i, max(n, 0)),
            ).fetchone()
        )
        fields = d.execute("select fields from records where id=%s", (i,)).fetchone()
        log(
            d,
            i,
            fields["fields"],
            e,
            gone["box"],
            "source_removed",
            req.state.account,
        )
    return {}


@app.get("/api/projects/{project}/callouts")
def callouts(project: str, type: str = "", q: str = ""):
    """Dimensions, tolerances and notes with parsed limits and their source location."""
    kinds = ["dimension", "tolerance", "gdt", "thread", "finish", "note", "balloon"]
    require(type in ["", *kinds], "Use one of: " + ", ".join(kinds), 422)
    with store.db() as d:
        require(
            d.execute("select 1 from projects where name=%s", (project,)).fetchone()
        )
        return d.execute(
            """select r.id as record, c.type, r.fields->>'text' as text,
                c.nominal, c.upper, c.lower, c.unit, c.symbol,
                f.name as file, s.revision, s.id as sheet, s.page+1 as page, r.box,
                r.method, r.flag>0 as uncertain, r.version>0 as edited
            from callouts c join records r on r.id=c.record
            join sheets s on s.id=r.sheet join files f on f.id=s.file
            join revisions v on v.id=s.revision
            where v.project=%(project)s and (%(type)s='' or c.type=%(type)s)
                and (%(q)s='' or strpos(lower(r.fields->>'text'),lower(%(q)s))>0)
            order by s.revision, s.id, r.id""",
            {"project": project, "type": type, "q": q.strip()},
        ).fetchall()


@app.get("/api/sheets/{sid}/attempts")
def attempts(sid: int):
    """Every extraction try for one sheet, including interrupted and retried ones."""
    sheet(sid)
    with store.db() as d:
        return d.execute(
            """select a.n,a.outcome,a.records,a.error,
            to_char(a.started,'YYYY-MM-DD HH24:MI:SS') as started,
            round(extract(epoch from a.finished-a.started)::numeric,2) as seconds
            from attempts a join jobs j on j.id=a.job where j.sheet=%s order by a.id""",
            (sid,),
        ).fetchall()


@app.post("/api/table/{sid}")
def check_table(sid: int):
    """One candidate per anchored row. Only the correction endpoint writes records."""
    s = sheet(sid)
    with store.db() as d:
        rows = [r for r in store.records(d, sid) if r["method"] == "Table OCR"]
    require(1 <= len(rows) <= 40, "Select one detected table of up to 40 rows.", 422)
    from .extract import bounds

    box = bounds([r["box"] for r in rows])
    require(
        (box[2] - box[0]) * (box[3] - box[1]) < 0.25
        and all(
            abs(r["box"][0] - box[0]) < 0.01 and abs(r["box"][2] - box[2]) < 0.01
            for r in rows
        ),
        "Review individually. Selected table is too large or split.",
        422,
    )
    require(
        all(
            abs(u["box"][3] - v["box"][1]) < 0.002 for u, v in itertools.pairwise(rows)
        ),
        "Table is discontinuous. Review individually.",
        422,
    )
    key, model = vision.configuration()
    require(key, "Set GEMINI_API_KEY in the local .env file for cloud review.", 503)
    crop = drawing.png(drawing.render(s["path"], s["page"], 3100, tuple(box)))
    try:
        candidates = store.cached(
            "table-v1:" + model + str(len(rows)) + hashlib.sha256(crop).hexdigest(),
            lambda: vision.read_table(len(rows), crop, key, model),
        )
    except (
        httpx.HTTPError,
        ValueError,
        AttributeError,
        KeyError,
        IndexError,
        TypeError,
    ):
        raise HTTPException(
            503,
            "Could not verify one response per row. Retry later or review manually.",
        )
    return {r["id"]: candidate for r, candidate in zip(rows, candidates, strict=True)}


@app.post("/api/model")
def model(file: UploadFile):
    with tempfile.TemporaryDirectory() as t:
        source = Path(t) / "model.step"
        raw = file.file.read(drawing.MODEL_BYTES + 1)
        require(raw, "Empty file. Choose a STEP model.", 422)
        source.write_bytes(raw)
        try:
            target = drawing.cad_to_pdf(source, Path(file.filename or "model").name)
            return json.loads(target.with_suffix(".json").read_text())
        except (OSError, ValueError) as e:
            raise HTTPException(
                422, "Cannot read this model. Use a STEP file up to 25 MB."
            ) from e


@app.get("/api/sheets/{sid}/model")
def stored_model(sid: int):
    """Triangles, size, solid count and volume of the 3D model a sheet was drawn from."""
    path = Path(sheet(sid)["path"]).with_suffix(".json")
    require(path.is_file(), "This sheet has no 3D model.")
    return Response(path.read_bytes(), media_type="application/json")


@app.get("/api/export/{project}/{fmt}")
def export(project: str, fmt: str, a: int = 0, b: int = 0, confirmed: bool = False):
    data = project_data(project)
    sheets = {s["id"]: s for s in data["sheets"]}
    require(sheets and (not a or a in sheets) and (not b or b in sheets))
    state = (
        "Incomplete"
        if any(s["state"] != "done" for s in sheets.values())
        else "Unverified"
    )
    data["status"] = state
    if a and b and sheets[a]["state"] == sheets[b]["state"] == "done":
        data["comparison"] = diff(a, b, confirmed)
    if fmt == "json":
        content = json.dumps(data, indent=2, ensure_ascii=False)
        mime = "application/json"
    elif fmt == "csv":
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(
            [
                "Status",
                "File",
                "Revision ID",
                "Sheet ID",
                "Page",
                "Record",
                "Parent",
                "Item",
                "Name",
                "Qty",
                "Material",
                "Source box",
                "Review",
            ]
        )
        for s in sheets.values():
            for r in s["records"]:
                if r["kind"] != "bom":
                    continue
                vals = [
                    s["source_name"],
                    s["revision"],
                    s["id"],
                    s["page"] + 1,
                    r["id"],
                    r["parent"] or "",
                    *[r["fields"][k] for k in ["item", "name", "qty", "material"]],
                    r["box"],
                    "Edited" if r["version"] else "Check",
                ]
                writer.writerow(
                    [state]
                    + [
                        ("'" + str(v))
                        if str(v).lstrip().startswith(("=", "-", "+", "@"))
                        else v
                        for v in vals
                    ]
                )
        content = stream.getvalue()
        mime = "text/csv"
    elif fmt == "html":
        content = report.render(project, data, a, b, sheet)
        mime = "text/html"
    else:
        raise HTTPException(404)
    return Response(
        content,
        media_type=mime,
        headers={"Content-Disposition": 'attachment; filename="review.' + fmt + '"'},
    )


if Path("web/dist").exists():
    app.mount("/", StaticFiles(directory="web/dist", html=True))
