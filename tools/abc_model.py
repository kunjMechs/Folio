"""Compare a public ABC dataset model with a drilled revision B through the real pipeline.

The model is downloaded, not bundled, because its copyright stays with its author:
    uv run python tools/abc_model.py
"""

import hashlib
import math
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import cad

ROOT = Path(".work/abc")
NAME = "00000050_80d90bfdd2e74e709956122a_step_000.step"
SOURCE = "https://deep-geometry.github.io/abc-dataset/data/" + NAME
SHA = "579e4b3e18709f6888a4179f189926e40c35a35c156392ec593105cf1650a60c"
HOLE = (0.0, 50.0)
RADIUS = 2.0
PLATE = 3.175


def fetch():
    file = ROOT / "ABC-A.step"
    if not file.exists():
        ROOT.mkdir(parents=True, exist_ok=True)
        r = httpx.get(SOURCE, follow_redirects=True, timeout=120)
        file.write_bytes(r.raise_for_status().content)
    if hashlib.sha256(file.read_bytes()).hexdigest() != SHA:
        raise ValueError("The ABC sample changed. Check it before scoring.")
    return file


def drill(source, target):
    """Cut the labeled hole along Y through the handle and save the result as one shape."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    _doc, tool = cad.read_step(source)
    x, z = HOLE
    axis = gp_Ax2(gp_Pnt(x, -50, z), gp_Dir(0, 1, 0))
    tube = BRepPrimAPI_MakeCylinder(axis, RADIUS, 100).Shape()
    writer = STEPControl_Writer()
    Interface_Static.SetIVal_s("write.step.assembly", 0)
    writer.Transfer(BRepAlgoAPI_Cut(tool.GetOneShape(), tube).Shape(), STEPControl_AsIs)
    writer.Write(str(target))


def main():
    from fastapi.testclient import TestClient

    from app import api, store, worker

    a, b = fetch(), ROOT / "ABC-B.step"
    drill(a, b)
    with store.temporary_workspace():
        client = TestClient(api.app)
        client.post("/api/login", json=api.ADMIN).raise_for_status()
        client.post(
            "/api/projects/ABC/revisions",
            files=[
                ("files", (a.name, a.read_bytes())),
                ("second", (b.name, b.read_bytes())),
            ],
        ).raise_for_status()
        while worker.step():
            pass
        sheets = client.get("/api/projects/ABC").json()["sheets"]
        result = client.get(f"/api/compare/{sheets[0]['id']}/{sheets[1]['id']}").json()
        volumes = [
            client.get(f"/api/sheets/{s['id']}/model").json()["volume"] for s in sheets
        ]
    regions = [r["type"] for r in result["regions"]]
    print("regions", regions)
    print("changes", [(c["type"], c["old"], c["new"]) for c in result["changes"]])
    print("volume", volumes)
    assert regions == ["Added"]
    assert [c["new"] for c in result["changes"] if c["type"] == "Check addition"] == [
        f"Ø{2 * RADIUS:g}"
    ]
    assert not any(c["type"] == "Check removal" for c in result["changes"])
    assert math.isclose(
        volumes[0] - volumes[1], math.pi * RADIUS**2 * PLATE, rel_tol=1e-3
    )


if __name__ == "__main__":
    main()
