import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.extract import extract


def evaluate(path, page, want):
    start = time.monotonic()
    rows = extract(Path("samples") / path, page)
    values = {}
    for r in rows:
        fields = r["fields"]
        if r["kind"] == "bom":
            values["qty" + fields["item"]] = fields["qty"]
        if r["kind"] == "title":
            values.update(fields)
        if r["kind"] == "callout" and any(c in fields["text"] for c in "Ø±+"):
            values["tolerance"] = fields["text"]
    errors = {k: (v, values.get(k)) for k, v in want.items() if values.get(k) != v}
    print(
        path,
        len(want) - len(errors),
        "/",
        len(want),
        round(time.monotonic() - start, 2),
        "s",
        errors,
    )
    return errors


def overlap(a, b):
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(
        0, min(a[3], b[3]) - max(a[1], b[1])
    )
    return inter / (sum((r[2] - r[0]) * (r[3] - r[1]) for r in (a, b)) - inter)


def changes(labels=None):
    """Score located records and revision changes through the real upload, queue and API.

    A change counts only with the right type and, for regions, an overlap of at least 0.5
    with its label. Extra predictions are errors too. Runs before any correction exists.
    """
    from fastapi.testclient import TestClient

    from app import api, store, worker

    labels = labels or json.loads(Path("samples/labels.json").read_text())
    W, H = labels["layout"]

    def unit(box):
        return box and [box[0] / W, box[1] / H, box[2] / W, box[3] / H]

    def run(names):
        with store.temporary_workspace():
            client = TestClient(api.app)
            client.post("/api/login", json=api.ADMIN).raise_for_status()
            for name in names:
                client.post(
                    "/api/projects/score/revisions",
                    files=[("files", (name, Path("samples", name).read_bytes()))],
                ).raise_for_status()
            while worker.step():
                pass
            project = client.get("/api/projects/score").json()
            a, b = [r["id"] for r in project["revisions"]]
            result = client.get(f"/api/revisions/{a}/{b}/changes").json()
            sourced = (
                client.get("/api/projects/score/bom").json()
                + client.get("/api/projects/score/callouts").json()
            )
            return project, result, sourced

    problems = {}
    for name, files in labels["pairs"].items():
        start = time.monotonic()
        project, result, sourced = run(files)
        plan = next(p for p in result["pairs"] if p.get("regions"))
        found = list(plan["regions"])
        hit = 0
        for kind, a, b in labels["visual"]:
            match = next(
                (
                    r
                    for r in found
                    if r["type"] == kind
                    and all(
                        (want is None and r[k] is None)
                        or (want and r[k] and overlap(unit(want), r[k]) >= 0.5)
                        for want, k in ((a, "a"), (b, "b"))
                    )
                ),
                None,
            )
            if match:
                found.remove(match)
                hit += 1
        got = [[c["kind"], c["field"], c["old"], c["new"]] for c in plan["changes"]]
        right = sum(c in got for c in labels["records"])
        boxes = {
            key: min(
                overlap(unit(want), r["box"])
                for s in project["sheets"]
                if s["id"] in (plan["a"], plan["b"])
                for r in s["records"]
                if (key == "tolerance" and "±" in r["fields"].get("text", ""))
                or (key == "screw_row" and r["fields"].get("item") == "2")
            )
            for key, want in labels["regions"].items()
        }
        traced = sum(
            bool(r["file"]) and r["page"] >= 1 and store.valid_box(r["box"])
            for r in sourced
        )
        print(
            f"{name} pair: visual {hit}/{len(labels['visual'])} found, {len(found)} extra"
            f" · records {right}/{len(labels['records'])} found, {len(got) - right} extra"
            f" · region overlap {min(boxes.values()):.2f}"
            f" · {traced}/{len(sourced)} rows and callouts traced"
            f" · {time.monotonic() - start:.1f} s"
        )
        if (
            hit < len(labels["visual"])
            or found
            or right < len(labels["records"])
            or len(got) != right
            or min(boxes.values()) < 0.5
            or traced != len(sourced)
            or not result["complete"]
        ):
            problems[name] = {"regions": found, "records": got, "boxes": boxes}
    _, control, _ = run(labels["control"])
    false = sum(len(p["regions"]) + len(p["changes"]) for p in control["pairs"])
    print(f"shifted control: {false} false changes")
    if false:
        problems["control"] = control["pairs"]
    try:
        import resource
    except ImportError:
        return problems
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    print(
        f"peak extraction memory {peak / (2**20 if sys.platform == 'darwin' else 2**10):.0f} MB"
    )
    return problems


if __name__ == "__main__":
    truth = json.loads(Path("samples/expected.json").read_text())
    failures = []
    for rev, exp in truth.items():
        want = {k: v for k, v in exp.items() if k not in ["qty", "sheet"]} | {
            "qty2": exp["qty"],
            "revision": rev,
            "scale": "NTS",
            "units": "mm",
        }
        failures.append(evaluate("Fixture-" + rev + ".pdf", exp["sheet"] - 1, want))
        failures.append(evaluate("Scan-" + rev + ".png", 0, want))
    failures.append(
        evaluate(
            "Scan-A.jpg", 0, {"qty2": "4", "part": "FP-120", "tolerance": "Ø12 ±0.10"}
        )
    )
    failures.append(evaluate("Mixed.pdf", 0, {"part": "M-4", "qty2": "4"}))
    failures.append(
        evaluate(
            "Heldout.pdf",
            0,
            {
                "part": "SP-07",
                "revision": "C",
                "units": "mm",
                "tolerance": "Ø24 ±0.2",
                "qty1": "12",
            },
        )
    )

    failures.append(changes())
    if any(failures):
        sys.exit(1)
