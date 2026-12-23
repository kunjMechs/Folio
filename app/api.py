import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles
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
    return await call_next(req)


def require(v, msg="Not found", status=404):
    if not v:
        raise HTTPException(status, msg)
    return v


def prepare(folder, inputs):
    folder.mkdir()
    total = 0
    pages = []
    for n, (name, f) in enumerate(inputs):
        suffix = Path(name).suffix.lower()
        require(
            suffix in [".pdf", ".png", ".jpeg", ".jpg"], "Use PDF, PNG or JPEG", 422
        )
        path = folder / (str(n) + suffix)
        digest = hashlib.sha256()
        with path.open("wb") as out:
            while chunk := f.read(1024**2):
                total += len(chunk)
                require(total <= 100000000, "Package exceeds 100 MB", 413)
                digest.update(chunk)
                out.write(chunk)
        for idx, (w, h) in enumerate(drawing.inspect(path)):
            require(
                0.08 < w / h < 12 and len(pages) < 50,
                "Check aspect ratio and 50-sheet limit",
                422,
            )
            pages.append((Path(name).name, str(path), idx, w, h, digest.hexdigest()))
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
        # Nothing enters the work queue until both revisions pass preflight.
        batches = [prepare(folder / "A", inputs)]
        if second:
            batches.append(prepare(folder / "B", second))
        ids = []
        with store.db() as d:
            for pages in batches:
                i = d.execute(
                    "insert into revisions(project,name) values(%s,%s) returning id",
                    (project, pages[0][0]),
                ).fetchone()["id"]
                for original, *page in pages:
                    s = d.execute(
                        "insert into sheets(revision,path,page,w,h,digest) values(%s,%s,%s,%s,%s,%s) returning id",
                        (i, *page),
                    ).fetchone()["id"]
                    d.execute(
                        "insert into source_files(sheet,name) values (%s,%s)",
                        (s, original),
                    )
                    d.execute("insert into jobs(sheet) values(%s)", (s,))
                ids.append(i)
        return {"revision_id": ids[0], "run_id": ids[0], "revision_ids": ids}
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
                "select project from revisions group by project order by max(id) desc"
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
        rev = [
            dict(r)
            for r in d.execute(
                "select id,project,name,to_char(created, 'YYYY-MM-DD HH24:MI:SS') as created from revisions where project=%s order by id",
                (project,),
            )
        ]
        rows = d.execute(
            "select s.id,s.revision,s.page,s.w,s.h,s.digest,coalesce((select name from source_files where sheet=s.id),r.name) as source_name,j.state,j.error,j.attempt from sheets s join jobs j on s.id=j.sheet join revisions r on s.revision=r.id where r.project=%s order by s.id",
            (project,),
        )
        sheets = [dict(r) | {"records": store.records(d, r["id"])} for r in rows]
        logs = [
            dict(r)
            for r in d.execute(
                "select h.id,h.record,h.old::text,h.new::text,h.reviewer,h.reason,to_char(h.at, 'YYYY-MM-DD HH24:MI:SS') as at,s.id as sheet,s.revision,s.page,coalesce((select name from source_files where sheet=s.id),r.name) as source_name,f.box from history h join records f on f.id=h.record join sheets s on s.id=f.sheet join revisions r on r.id=s.revision where r.project=%s order by h.id desc",
                (project,),
            )
        ]
    return dict(revisions=rev, sheets=sheets, history=logs)


@app.post("/api/retry/{s}")
def retry(s: int):
    with store.db() as d:
        require(
            d.execute(
                "update jobs set state='queued',attempt=0,error=NULL where sheet=%s and state='failed'",
                (s,),
            ).rowcount
        )


def sheet(s):
    with store.db() as d:
        return require(d.execute("select * from sheets where id=%s", (s,)).fetchone())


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
def annotate(sid: int, e: Annotation):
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
            d, sid, dict(kind=e.kind, box=e.box, method="Manual", fields=e.fields)
        )
        d.execute("update records set original='{}',version=1 where id=%s", (i,))
        if e.kind == "bom":
            store.relink(d, sid)
        d.execute(
            "insert into history(record,old,new,reviewer,reason) values(%s,%s,%s,%s,%s)",
            (i, Jsonb({}), Jsonb(e.fields), e.reviewer, e.reason),
        )
    return {"id": i}


@app.patch("/api/records/{i}")
def edit(i: int, e: Edit):
    with store.db() as d:
        # Serialize edits within one sheet since a parent edit may relink siblings.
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
            "Invalid fields",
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
        d.execute(
            "insert into history(record,old,new,reviewer,reason) values(%s,%s,%s,%s,%s)",
            (i, Jsonb(row["fields"]), new, e.reviewer, e.reason),
        )
    return {"version": e.version + 1}


@app.get("/api/compare/{a}/{b}")
def diff(a: int, b: int, confirmed: bool = False):
    x, y = sheet(a), sheet(b)
    with store.db() as d:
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
    key = f"diff5:{x['digest']}:{x['page']}:{y['digest']}:{y['page']}"
    result = store.cached(
        key,
        lambda: compare.visual(
            x, y, [r["box"] for r in left + right if r["method"].endswith("OCR")]
        ),
    )
    changes = compare.semantic(left, right, result.get("offset", (0, 0)))
    noise = []
    if result["aligned"] and not any(result.get("offset", [])):
        changes, noise = compare.separate_ocr_noise(x, y, left + right, changes)
    return result | dict(changes=changes, ocr_discrepancies=noise)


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
    src = sheet(r["sheet"])
    l, t, u, v = r["box"]
    area = (max(0, l - 0.009), max(0, t - 0.009), min(1, u + 0.009), min(1, v + 0.009))
    return Response(
        drawing.png(drawing.render(src["path"], src["page"], 2600, area)),
        media_type="image/png",
    )


@app.post("/api/vision/{i}")
def transcribe(i: int):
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
        return {
            "text": store.cached(
                "vision" + model + hashlib.sha256(crop).hexdigest(),
                lambda: vision.suggest(crop, key, model),
            )
        }
    except Exception:
        raise HTTPException(503, "Vision unavailable. Verify manually or retry later.")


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
        all(abs(u["box"][3] - v["box"][1]) < 0.002 for u, v in zip(rows, rows[1:])),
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
    except Exception:
        raise HTTPException(
            503,
            "Could not verify one response per row. Retry later or review manually.",
        )
    return {r["id"]: candidate for r, candidate in zip(rows, candidates, strict=True)}


@app.post("/api/model")
def model(file: UploadFile):
    root = Path(
        os.getenv("FREECAD_RESOURCES", "/Applications/FreeCAD.app/Contents/Resources")
    )
    require(
        (root / "bin/python").is_file(),
        "Optional STEP inspection requires FreeCAD. Check FREECAD_RESOURCES.",
        503,
    )
    with tempfile.TemporaryDirectory() as t:
        source = Path(t) / "model.step"
        out = Path(t) / "result.json"
        raw = file.file.read(25000001)
        require(
            len(raw) <= 25000000 and raw.lstrip().startswith(b"ISO-10303-21"),
            "Use a STEP file up to 25 MB.",
            422,
        )
        source.write_bytes(raw)
        try:
            subprocess.run(
                [
                    str(root / "bin/python"),
                    str(Path("tools/cad.py").resolve()),
                    str(source),
                    str(out),
                ],
                cwd=t,
                env={
                    "PATH": "/usr/bin:/bin",
                    "PYTHONPATH": str(root / "lib"),
                    "HOME": t,
                },
                timeout=50,
                capture_output=True,
                check=True,
            )
            require(out.stat().st_size < 40000000)
            return json.loads(out.read_text())
        except Exception:
            raise HTTPException(
                422, "Cannot tessellate this model within the preview limits."
            )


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
