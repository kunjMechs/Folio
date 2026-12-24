"""Turn a STEP model or a DXF drawing into vector PDF sheets. Runs in its own process."""

import json
import math
import re
import sys
from itertools import groupby
from pathlib import Path

import pymupdf as fitz

PT = 72 / 25.4
SCALES = [k * 10**p for p in range(3, -6, -1) for k in (5, 2, 1) if k * 10**p <= 1000]
INK = (0.1, 0.18, 0.26)


def ratio(scale):
    return f"{scale:g}:1" if scale >= 1 else f"1:{1 / scale:g}"


def read_step(path):
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFDoc import XCAFDoc_DocumentTool

    doc = TDocStd_Document(TCollection_ExtendedString("folio"))
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    reader.SetMatMode(True)
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.Transfer(doc):
        raise ValueError("Unreadable STEP file")
    return doc, XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())


def label_name(label):
    from OCP.TDataStd import TDataStd_Name

    name = TDataStd_Name()
    if not label.FindAttribute(TDataStd_Name.GetID_s(), name):
        return ""
    return " ".join(name.Get().ToExtString().split())


def attributes(label):
    from OCP.TDF import TDF_AttributeIterator

    walk = TDF_AttributeIterator(label)
    while walk.More():
        yield walk.Value()
        walk.Next()


def material(label):
    from OCP.TDataStd import TDataStd_TreeNode
    from OCP.XCAFDoc import XCAFDoc, XCAFDoc_Material

    link = XCAFDoc.MaterialRefGUID_s()
    if not label.IsAttribute(link):
        return ""
    for node in attributes(label):
        if (
            isinstance(node, TDataStd_TreeNode)
            and node.ID().IsSame(link)
            and node.HasFather()
        ):
            for found in attributes(node.Father().Label()):
                if isinstance(found, XCAFDoc_Material) and found.GetName():
                    return " ".join(found.GetName().ToCString().split())
    return ""


def structure(label, prefix="", depth=0):
    """Rows of item, name, quantity and material, one per distinct part under each assembly."""
    from OCP.collections import Sequence_TDF_Label
    from OCP.TCollection import TCollection_AsciiString
    from OCP.TDF import TDF_Label, TDF_Tool
    from OCP.XCAFDoc import XCAFDoc_ShapeTool

    children = Sequence_TDF_Label()
    if depth > 8 or not XCAFDoc_ShapeTool.GetComponents_s(label, children):
        return []
    parts = {}
    for i in range(1, children.Length() + 1):
        target = TDF_Label()
        if XCAFDoc_ShapeTool.GetReferredShape_s(children.Value(i), target):
            key = TCollection_AsciiString()
            TDF_Tool.Entry_s(target, key)
            parts.setdefault(key.ToCString(), [target, 0])[1] += 1
    rows = []
    for n, (target, count) in enumerate(parts.values(), 1):
        item = f"{prefix}{n}"
        rows.append(
            (item, label_name(target) or "Unnamed", str(count), material(target) or "-")
        )
        rows += structure(target, item + ".", depth + 1)
    return rows


def explore(shape, kind):
    from OCP.TopExp import TopExp_Explorer

    walk = TopExp_Explorer(shape, kind)
    while walk.More():
        yield walk.Current()
        walk.Next()


def bounds(shape):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib

    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    if box.IsVoid():
        raise ValueError("The model holds no geometry")
    low, high = box.CornerMin(), box.CornerMax()
    return [[p.X(), p.Y(), p.Z()] for p in (low, high)]


def mesh(shape, size):
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    BRepMesh_IncrementalMesh(shape, max(size) / 800, False, 0.35, True)
    vertices, faces = [], []
    for f in explore(shape, TopAbs_FACE):
        place = TopLoc_Location()
        t = BRep_Tool.Triangulation_s(TopoDS.Face(f), place)
        if t is None:
            continue
        base = len(vertices) - 1
        for i in range(1, t.NbNodes() + 1):
            p = t.Node(i).Transformed(place.Transformation())
            vertices.append([round(v, 5) for v in (p.X(), p.Y(), p.Z())])
        for i in range(1, t.NbTriangles() + 1):
            a, b, c = t.Triangle(i).Get()
            if f.Orientation() == TopAbs_REVERSED:
                b, c = c, b
            faces.append([base + a, base + b, base + c])
        if len(faces) > 600000:
            raise ValueError("The model is too detailed")
    return vertices, faces


def holes(shape):
    """Radius, axis direction and centre of each cylindrical hole."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopoDS import TopoDS

    found = {}
    for f in explore(shape, TopAbs_FACE):
        s = BRepAdaptor_Surface(TopoDS.Face(f))
        if s.GetType() != GeomAbs_Cylinder:
            continue
        cylinder = s.Cylinder()
        if (f.Orientation() == TopAbs_REVERSED) != cylinder.Direct():
            continue
        turn = abs(s.LastUParameter() - s.FirstUParameter())
        d, c = cylinder.Axis().Direction(), cylinder.Axis().Location()
        d, c = (d.X(), d.Y(), d.Z()), (c.X(), c.Y(), c.Z())
        axis = next((i for i in range(3) if abs(d[i]) > 0.9999), None)
        if axis is None:
            continue
        across = tuple(round(c[i], 3) for i in range(3) if i != axis)
        key = (round(cylinder.Radius(), 4), axis, across)
        found[key] = found.get(key, 0) + turn
    return sorted(k for k, turn in found.items() if turn > 1.5 * math.pi)


def outline(shape, direction, across):
    """Visible edges seen along one axis as polylines, hidden lines removed."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepLib import BRepLib
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS

    algo = HLRBRep_Algo()
    algo.Add(shape)
    algo.Projector(
        HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*direction), gp_Dir(*across)))
    )
    algo.Update()
    algo.Hide()
    shapes = HLRBRep_HLRToShape(algo)
    lines = []
    for part in (shapes.VCompound(), shapes.OutLineVCompound()):
        if part is None or part.IsNull():
            continue
        BRepLib.BuildCurves3d_s(part)
        for e in explore(part, TopAbs_EDGE):
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            points = GCPnts_QuasiUniformDeflection(c, 0.02 + c.Tolerance())
            if points.IsDone() and points.NbPoints() > 1:
                lines.append(
                    [
                        (points.Value(i).X(), points.Value(i).Y())
                        for i in range(1, points.NbPoints() + 1)
                    ]
                )
    return lines


def header(path):
    """Author and date from the STEP file header."""
    text = path.read_bytes()[:20000].decode("latin-1")
    m = re.search(
        r"FILE_NAME\s*\(\s*'(?:[^']|'')*'\s*,\s*'(\d{4}-\d\d-\d\d)[^']*'\s*,\s*\(\s*'([^']*)'",
        text,
    )
    if not m:
        return "", ""
    return ("" if m[2].strip().lower() in ("author", "") else m[2].strip()), m[1]


VIEWS = {
    "TOP": ((0, 0, 1), (1, 0, 0), (0, 1), 2, (40, 60, 640, 330)),
    "FRONT": ((0, -1, 0), (1, 0, 0), (0, 2), 1, (40, 360, 640, 600)),
    "RIGHT": ((1, 0, 0), (0, 1, 0), (1, 2), 0, (700, 360, 1150, 600)),
}


def step(source, name, target):
    from OCP.BRepGProp import BRepGProp
    from OCP.collections import Sequence_TDF_Label
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID

    _doc, tool = read_step(source)
    free = Sequence_TDF_Label()
    tool.GetFreeShapes(free)
    shape = tool.GetOneShape()
    if not free.Length() or shape is None or shape.IsNull():
        raise ValueError("The model holds no geometry")
    low, high = bounds(shape)
    size = [b - a for a, b in zip(low, high, strict=True)]
    solids = sum(1 for _ in explore(shape, TopAbs_SOLID))
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    vertices, faces = mesh(shape, size)
    summary = {
        "bounds": [round(v, 4) for v in size],
        "solids": solids,
        "volume": round(abs(props.Mass()), 3) if solids else None,
    }
    target.with_suffix(".json").write_text(
        json.dumps(summary | {"vertices": vertices, "faces": faces})
    )

    rows = []
    for i in range(1, free.Length() + 1):
        rows += structure(free.Value(i), f"{i}." if free.Length() > 1 else "")
    shown = rows[:60]
    page = fitz.open().new_page(width=1191, height=842 + max(0, len(shown) - 7) * 22)
    foot = page.rect.height - 210

    def label(x, y, text, size=11, bold=False):
        page.insert_text(
            (x, y), text, fontsize=size, fontname="hebo" if bold else "helv", color=INK
        )

    fits = [
        min((r - l) / max(size[u], 1e-9), (b - t) / max(size[v], 1e-9))
        for _, _, (u, v), _, (l, t, r, b) in VIEWS.values()
    ]
    scale = next((s for s in SCALES if s * PT <= min(fits)), SCALES[-1])
    cylinders = holes(shape)
    page.draw_rect((16, 16, 1175, page.rect.height - 16), color=INK, width=1.4)
    label(30, 40, "GENERATED FROM 3D MODEL", 12, True)
    for view, (direction, across, (u, v), depth, (l, _t, _r, b)) in VIEWS.items():

        def put(x, y, l=l, b=b, u=u, v=v):
            return (
                l + (x - low[u]) * scale * PT,
                b - (y - low[v]) * scale * PT,
            )

        shape_ = page.new_shape()
        for points in outline(shape, direction, across):
            shape_.draw_polyline([put(*p) for p in points])
        shape_.finish(color=INK, width=0.9, closePath=False)
        shape_.commit()
        label(l, b + 24, f"{view} VIEW", 9)
        taken = []
        for radius, axis, centre in cylinders:
            if axis != depth:
                continue
            x, y = put(*centre)
            reach = radius * scale * PT * 0.75 + 8
            x, y = x + reach, y - reach
            while any(abs(x - p) < 34 and abs(y - q) < 10 for p, q in taken):
                y -= 11
            taken.append((x, y))
            if len(taken) <= 60:
                label(x, y, f"Ø{2 * radius:.4g}", 9)
    for k, (axis, value) in enumerate(zip("XYZ", size, strict=True)):
        label(700, 80 + 22 * k, f"Overall {axis}: {value:.6g} mm", 11)
    label(700, 146, f"Solids: {solids}", 11)
    if solids:
        label(700, 168, f"Volume: {summary['volume']:.6g} mm3", 11)

    stem = Path(name).stem
    m = re.fullmatch(r"(.+?)[-_ ](?:rev[-_ .]?)?([A-Za-z])", stem, re.IGNORECASE)
    author, date = header(source)
    if shown:
        table = [("ITEM", "PART NAME", "QTY", "MATERIAL"), *shown]
        xs = [22, 92, 400, 460, 640]
        for n, row in enumerate(table):
            y = foot + 22 * n
            for x, t in zip(xs, row, strict=False):
                limit = 44 if x == 92 else 26
                label(x + 8, y + 15, t[:limit], 10, n == 0)
        end = foot + 22 * len(table)
        for n in range(len(table) + 1):
            page.draw_line((22, foot + 22 * n), (640, foot + 22 * n), color=INK)
        for x in xs:
            page.draw_line((x, foot), (x, end), color=INK)
        if len(rows) > len(shown):
            label(30, end + 14, f"NOTE: {len(rows) - len(shown)} more rows not shown")
    title = [
        ("Part number", m[1] if m else stem),
        ("Revision", m[2].upper() if m else ""),
        ("Scale", ratio(scale)),
        ("Units", "mm"),
        ("Author", author),
        ("Date", date),
        ("Sheet", "01"),
    ]
    for k, (key, value) in enumerate((k, v) for k, v in title if v):
        label(700 + 240 * (k % 2), foot + 22 + 34 * (k // 2), f"{key}: {value}", 12)
    page.parent.save(target, deflate=True)


GLYPHS = dict(zip("abcdefghijklmnprstu", "∠⊥⏥⌓○∥⌭↗⌯⌖⌒ⓁⓂØⓅ◎Ⓢ⌰⏤", strict=True))
FACES = ("helv", "symbol1", "symbol2", "math", "cjk")


def tolerance_cells(content):
    """Rows of cell texts from a DXF tolerance string, with symbol font letters as Unicode."""
    content = re.sub(
        r"\{\\F(?:gdt|amgdt)[^;]*;([^}]*)\}",
        lambda m: "".join(GLYPHS.get(c.lower(), c) for c in m[1]),
        content,
        flags=re.IGNORECASE,
    ).replace("%%c", "Ø")
    content = re.sub(r"\\[A-Za-z][^;]*;|[{}]", "", content)
    rows = [[c.strip() for c in row.split("%%v")] for row in content.split("^J")]
    return [[c for c in row if c] for row in rows if any(row)]


def expand_tolerances(doc):
    """Draw feature control frames, which the DXF renderer leaves out, as cells and text."""
    from ezdxf.math import Vec2

    signs = set(GLYPHS.values()) - {"Ø"}
    for block in doc.blocks:
        for e in list(block.query("TOLERANCE")):
            style = doc.dimstyles.get(e.dxf.get("dimstyle", "Standard"))
            size = 2.5
            if style:
                size = style.dxf.get("dimtxt", 2.5) * (
                    style.dxf.get("dimscale", 1) or 1
                )
            along = Vec2(e.dxf.get("x_axis_vector", (1, 0))).normalize()
            up = along.orthogonal()
            for n, row in enumerate(tolerance_cells(e.dxf.get("content", ""))):
                at = Vec2(e.dxf.insert) - up * (2 * size * n)
                for cell in row:
                    plain = "".join("MI" if c in signs else c for c in cell)
                    width = fitz.get_text_length(plain, fontsize=size / 0.718)
                    end = at + along * (width + size)
                    block.add_lwpolyline(
                        [
                            at + up * size,
                            end + up * size,
                            end - up * size,
                            at - up * size,
                        ],
                        close=True,
                    )
                    block.add_text(
                        cell,
                        height=size,
                        rotation=along.angle_deg,
                        dxfattribs={"insert": at + (along - up) * size / 2},
                    )
                    at = end


def write(page, at, text, size, angle, faces, hidden):
    """Place text with whichever bundled font holds each character."""
    x = at.x
    for name, group in groupby(
        text, lambda c: next((n for n in FACES if faces[n].has_glyph(ord(c))), "helv")
    ):
        run = "".join(group)
        if name != "helv":
            page.insert_font(name, fontbuffer=faces[name].buffer)
        page.insert_text(
            (x, at.y),
            run,
            fontsize=size,
            fontname=name,
            render_mode=3 if hidden else 0,
            morph=(at, fitz.Matrix(angle)),
        )
        x += faces[name].text_length(run, size)


def dxf(source, target):
    from ezdxf import recover
    from ezdxf.addons.drawing import Frontend, RenderContext, layout, pymupdf
    from ezdxf.addons.drawing.config import (
        BackgroundPolicy,
        ColorPolicy,
        Configuration,
        ImagePolicy,
    )
    from ezdxf.bbox import extents
    from ezdxf.math import Vec2

    doc, audit = recover.readfile(source)
    if audit.has_errors:
        raise ValueError("The DXF file is damaged")
    expand_tolerances(doc)
    faces = {n: fitz.Font(n) for n in FACES}
    signs = set(GLYPHS.values()) - {"Ø"}
    papers = [
        p
        for p in doc.layouts
        if not p.is_modelspace and any(e.dxftype() != "VIEWPORT" for e in p)
    ]
    sheets = papers or [doc.modelspace()]
    if len(sheets) > 50 or not any(len(s) for s in sheets):
        raise ValueError("Expected 1-50 drawn layouts")
    config = Configuration(
        background_policy=BackgroundPolicy.WHITE,
        color_policy=ColorPolicy.BLACK,
        image_policy=ImagePolicy.RECT,
    )
    out = fitz.open()
    for sheet in sheets:
        size = extents(sheet, fast=True).size
        longest = max(size.x, size.y, 1e-6)
        scale = next((s for s in SCALES if s * longest <= 1150), SCALES[-1])
        backend = pymupdf.PyMuPdfBackend()
        front = Frontend(RenderContext(doc), backend, config=config)
        texts = []
        draw = front.pipeline.draw_text

        def keep(text, transform, properties, height, *rest, draw=draw, texts=texts):
            shown = signs.isdisjoint(text)
            texts.append((text, transform, height, shown))
            if shown:
                draw(text, transform, properties, height, *rest)

        front.pipeline.draw_text = keep
        front.draw_layout(sheet)
        settings = layout.Settings(fit_page=False, scale=scale)
        blank = layout.Page(0, 0, layout.Units.mm, layout.Margins.all(10))
        box = backend.player().bbox()
        final = layout.Layout(box, flip_y=False)
        size = final.get_final_page(blank, settings)
        pdf = fitz.open(stream=backend.get_pdf_bytes(blank, settings=settings))
        page = pdf[0]
        left, top = box.extmin.x, box.extmax.y

        def spot(v, left=left, top=top, scale=scale):
            return fitz.Point(
                (10 + (v.x - left) * scale) * PT, (10 + (top - v.y) * scale) * PT
            )

        if abs(page.rect.width - size.width * PT) > 2:
            raise ValueError("Unexpected page size")
        for text, transform, height, shown in texts:
            start, along = (
                Vec2(v) for v in transform.transform_vertices([(0, 0, 0), (1, 0, 0)])
            )
            up = Vec2(transform.transform((0, height, 0))) - start
            a, b = spot(start), spot(along)
            span = fitz.Point(b - a)
            if not text.strip() or not up.magnitude or not abs(span):
                continue
            angle = math.degrees(math.atan2(-span.y, span.x))
            write(
                page,
                a,
                text.strip(),
                max(0.5, up.magnitude * scale * PT / 0.718),
                angle,
                faces,
                shown,
            )
        out.insert_pdf(pdf)
    out.subset_fonts()
    out.save(target, deflate=True)


if __name__ == "__main__":
    source, name, target = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    if source.suffix == ".dxf":
        dxf(source, target)
    else:
        step(source, name, target)
