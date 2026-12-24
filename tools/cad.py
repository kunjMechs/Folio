"""Run with the FreeCAD bundled Python. Inputs and outputs are local files."""

# isort: off
# FreeCAD initializes the Python global namespace on import.
import FreeCAD as cad
import Part
import json
import sys
import pathlib

V = cad.Vector


def build(b):
    s = Part.makeBox(120, 60, 10)
    for x, y, r in [(60, 30, 6), (80 + 8 * b, 30, 3), (25, 30, 4)] + [
        (x, y, 2.5) for x in ([10, 60, 110] if b else [10, 110]) for y in (10, 50)
    ]:
        if b and x == 25:
            continue
        s = s.cut(Part.makeCylinder(r, 10, V(x, y, 0)))
    return s


def inspect(path):
    s = Part.read(str(path))
    box = s.BoundBox
    points, faces = s.tessellate(0.15)
    return {
        "bounds": [box.XLength, box.YLength, box.ZLength],
        "solids": len(s.Solids),
        "vertices": [list(v) for v in points],
        "faces": faces,
    }


if __name__ == "__main__":
    if len(sys.argv) > 1:
        pathlib.Path(sys.argv[2]).write_text(json.dumps(inspect(sys.argv[1])))
    else:
        for b in (0, 1):
            s = build(b)
            path = "samples/Plate-" + ("AB"[b]) + ".step"
            s.exportStep(path)
            print(
                path,
                inspect(path)["bounds"],
                [
                    (e.Curve.Center.x, e.Curve.Radius)
                    for e in s.Edges
                    if isinstance(e.Curve, Part.Circle) and e.Curve.Center.z == 10
                ],
            )
