"""3D models and DXF drawings go through the same queue, viewer and comparison as a PDF."""

import io
import math
from pathlib import Path

import ezdxf
import pytest

from app import worker


def send(client, a, b=None, project="cad"):
    files = [("files", a)] + ([("second", b)] if b else [])
    reply = client.post(f"/api/projects/{project}/revisions", files=files)
    assert reply.status_code == 202, reply.text
    while worker.step():
        pass
    data = client.get(f"/api/projects/{project}").json()
    assert all(s["state"] == "done" for s in data["sheets"])
    return data


def fields(sheet, kind):
    return [r["fields"] for r in sheet["records"] if r["kind"] == kind]


def plate(letter):
    return f"Plate-{letter}.step", Path(f"samples/Plate-{letter}.step").read_bytes()


def test_step_revisions_are_stored_read_and_compared(client):
    data = send(client, plate("A"), plate("B"))
    a, b = data["sheets"]
    title = {k: v for f in fields(a, "title") for k, v in f.items()}
    assert title["part"] == "Plate" and title["revision"] == "A"
    assert title["units"] == "mm" and title["scale"]
    sizes = sorted(f["text"] for f in fields(a, "callout") if f["text"][0] == "Ø")
    assert sizes == ["Ø12", "Ø5", "Ø5", "Ø5", "Ø5", "Ø6", "Ø8"]
    assert all(r["box"] and r["method"] == "Vector" for r in a["records"])
    result = client.get(f"/api/compare/{a['id']}/{b['id']}").json()
    assert result["aligned"]
    changes = {(c["type"], c["old"] or c["new"]) for c in result["changes"]}
    assert ("Check removal", "Ø8") in changes and ("Check addition", "Ø5") in changes
    assert {"Moved", "Added", "Removed"} <= {r["type"] for r in result["regions"]}


def test_stored_model_can_be_opened_in_3d(client):
    (sheet,) = send(client, plate("A"))["sheets"]
    assert sheet["model"]
    model = client.get(f"/api/sheets/{sheet['id']}/model").json()
    assert model["bounds"] == pytest.approx([120, 60, 10])
    assert model["solids"] == 1 and len(model["faces"]) > 20
    assert model["volume"] == pytest.approx(
        72000 - 10 * math.pi * (36 + 9 + 16 + 4 * 6.25), abs=1
    )
    send(client, ("a.pdf", Path("samples/Heldout.pdf").read_bytes()), project="flat")
    (flat,) = client.get("/api/projects/flat").json()["sheets"]
    assert not flat["model"]
    assert client.get(f"/api/sheets/{flat['id']}/model").status_code == 404


def assembly(tmp_path):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Trsf, gp_Vec
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.TCollection import TCollection_ExtendedString, TCollection_HAsciiString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_DocumentTool

    doc = TDocStd_Document(TCollection_ExtendedString("folio"))
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())

    def name(label, text):
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(text))
        return label

    def at(x, y, z):
        t = gp_Trsf()
        t.SetTranslation(gp_Vec(x, y, z))
        return TopLoc_Location(t)

    base = name(
        tool.AddShape(BRepPrimAPI_MakeBox(80, 40, 6).Shape(), False), "Base plate"
    )
    pin = name(tool.AddShape(BRepPrimAPI_MakeCylinder(3, 20).Shape(), False), "Pin")
    knob = name(tool.AddShape(BRepPrimAPI_MakeBox(8, 8, 8).Shape(), False), "Knob")
    handle, top = name(tool.NewShape(), "Handle"), name(tool.NewShape(), "Clamp")
    tool.AddComponent(handle, knob, at(0, 0, 0))
    tool.AddComponent(handle, pin, at(4, 4, 8))
    tool.AddComponent(top, base, at(0, 0, 0))
    for x in (10, 40, 70):
        tool.AddComponent(top, pin, at(x, 20, 6))
    tool.AddComponent(top, handle, at(50, 10, 6))
    materials = XCAFDoc_DocumentTool.MaterialTool_s(doc.Main())
    steel, blank = TCollection_HAsciiString("Steel"), TCollection_HAsciiString("")
    materials.SetMaterial(base, steel, blank, 7.85, blank, blank)
    tool.UpdateAssemblies()
    writer = STEPCAFControl_Writer()
    writer.Transfer(doc)
    writer.Write(str(tmp_path / "Clamp.step"))
    return "Clamp.step", (tmp_path / "Clamp.step").read_bytes()


def test_step_assembly_becomes_a_nested_parts_list(client, tmp_path):
    send(client, assembly(tmp_path))
    rows = client.get("/api/projects/cad/bom").json()
    assert [(r["path"], r["name"], int(r["qty"])) for r in rows] == [
        (["1"], "Base plate", 1),
        (["2"], "Pin", 3),
        (["3"], "Handle", 1),
        (["3", "3.1"], "Knob", 1),
        (["3", "3.2"], "Pin", 1),
    ]
    assert [r["material"] for r in rows] == ["Steel", "-", "-", "-", "-"]


def plan(moved=0, text="Ø12 ±0.10"):
    doc = ezdxf.new(units=4)
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (240, 0), (240, 120), (0, 120)], close=True)
    m.add_circle((60, 60), 12)
    m.add_circle((160 + moved, 60), 8)
    for k, t in enumerate(["Part number: 00417-A", "Revision: B", "Sheet: 01", text]):
        m.add_text(t, height=4, dxfattribs={"insert": (10, 150 + 12 * k)})
    m.add_text("120.50", height=4, rotation=90, dxfattribs={"insert": (-6, 55)})
    s = io.StringIO()
    doc.write(s)
    return "plan.dxf", s.getvalue().encode()


def test_dxf_text_is_read_from_the_file_not_by_ocr(client):
    (sheet,) = send(client, plan())["sheets"]
    found = {v: r for r in sheet["records"] for v in r["fields"].values()}
    assert {"00417-A", "B", "01", "Ø12 ±0.10", "120.50"} <= set(found)
    assert all(r["method"] == "Vector" for r in found.values())
    x, y, u, v = found["120.50"]["box"]
    assert (v - y) * sheet["h"] > (u - x) * sheet["w"]


def test_dxf_revisions_show_the_moved_circle(client):
    a, b = send(client, plan(), plan(moved=20, text="Ø12 ±0.05"))["sheets"]
    result = client.get(f"/api/compare/{a['id']}/{b['id']}").json()
    assert result["aligned"] and [r["type"] for r in result["regions"]] == ["Moved"]
    assert [(c["old"], c["new"]) for c in result["changes"]] == [
        ("Ø12 ±0.10", "Ø12 ±0.05")
    ]


def test_dxf_paper_layouts_become_sheets(client):
    doc = ezdxf.new(units=4)
    doc.modelspace().add_circle((0, 0), 20)
    for n in ("Layout1", "Details"):
        p = doc.layout(n) if n in doc.layout_names() else doc.new_layout(n)
        p.add_text(f"NOTE: {n}", height=5, dxfattribs={"insert": (20, 20)})
        p.add_line((0, 0), (200, 100))
    s = io.StringIO()
    doc.write(s)
    data = send(client, ("two.dxf", s.getvalue().encode()))
    assert len(data["sheets"]) == 2


def test_dwg_is_refused_with_the_way_out(client):
    reply = client.post(
        "/api/projects/cad/revisions", files={"files": ("a.dwg", b"AC1032")}
    )
    assert reply.status_code == 422 and "DXF" in reply.json()["detail"]


def drilled(folder, letter, *centres):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    shape = BRepPrimAPI_MakeBox(200, 100, 5).Shape()
    for x, y in centres:
        axis = gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1))
        shape = BRepAlgoAPI_Cut(
            shape, BRepPrimAPI_MakeCylinder(axis, 1, 7).Shape()
        ).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    file = folder / f"Bar-{letter}.step"
    writer.Write(str(file))
    return file.name, file.read_bytes()


def test_small_added_hole_is_shown_as_a_region(client, tmp_path):
    a, b = send(
        client,
        drilled(tmp_path, "A", (30, 30)),
        drilled(tmp_path, "B", (30, 30), (120, 60)),
    )["sheets"]
    result = client.get(f"/api/compare/{a['id']}/{b['id']}").json()
    assert [r["type"] for r in result["regions"]] == ["Added"]


def drawn(client, doc):
    s = io.StringIO()
    doc.write(s)
    (sheet,) = send(client, ("extra.dxf", s.getvalue().encode()))["sheets"]
    return sheet, [
        r["fields"]["text"] for r in sheet["records"] if r["kind"] == "callout"
    ]


def test_dxf_dimensions_and_tolerance_frames_are_read(client):
    doc = ezdxf.new(units=4, setup=True)
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (240, 0), (240, 120), (0, 120)], close=True)
    m.add_linear_dim(
        (0, -20),
        (0, 0),
        (240, 0),
        override={
            "dimtxt": 5,
            "dimtol": 1,
            "dimtp": 0.2,
            "dimtm": 0.2,
            "dimtdec": 1,
            "dimtfac": 1,
        },
    ).render()
    m.new_entity(
        "TOLERANCE",
        {
            "insert": (20, 150),
            "content": r"{\Fgdt;j}%%v{\Fgdt;n}0.05{\Fgdt;m}%%vA%%vB",
        },
    )
    m.add_text("材料 Ω", height=5, dxfattribs={"insert": (150, 150)})
    sheet, texts = drawn(client, doc)
    assert any(t.startswith("240") and "0.2" in t for t in texts)
    (frame,) = [r for r in sheet["records"] if "⌖" in r["fields"].get("text", "")]
    assert frame["fields"]["text"] == "⌖ Ø0.05Ⓜ A B"
    assert frame["detail"]["symbol"] == "⌖" and frame["detail"]["nominal"] == 0.05


def test_dxf_never_draws_files_from_this_computer(client, tmp_path):
    from PIL import Image

    secret = tmp_path / "secret.png"
    Image.new("RGB", (400, 400), "black").save(secret)
    doc = ezdxf.new(units=4)
    m = doc.modelspace()
    m.add_line((0, 0), (200, 100))
    ref = doc.add_image_def(str(secret), (400, 400))
    m.add_image(ref, insert=(20, 20), size_in_units=(80, 80))
    sheet, _ = drawn(client, doc)
    tile = Image.open(io.BytesIO(client.get(f"/api/tiles/{sheet['id']}/0/0/0").content))
    dark = sum(tile.convert("L").histogram()[:100])
    assert dark < tile.width * tile.height * 0.05
