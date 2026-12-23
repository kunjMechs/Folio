import hashlib
import json
from pathlib import Path

import pymupdf as f
from PIL import Image

root = Path("samples")


def sheet(doc, b, detail=False):
    p = doc.new_page(width=1000, height=680)
    ink = (0.10, 0.18, 0.26)

    def line(x, y, u, v, w=0.7, d=None):
        p.draw_line((x, y), (u, v), color=ink, width=w, dashes=d)

    def box(x, y, u, v, w=1):
        p.draw_rect((x, y, u, v), color=ink, width=w)

    def label(x, y, t, z=13, bold=False, r=0):
        p.insert_text(
            (x, y),
            t,
            fontname="hebo" if bold else "helv",
            fontsize=z,
            color=ink,
            rotate=r,
        )

    box(16, 16, 984, 664, 1.6)
    box(22, 22, 978, 658, 0.45)
    label(
        39,
        49,
        "FP-120    /    "
        + ("SECTION  A - A" if detail else "FIXTURE PLATE    /    PLAN VIEW"),
        14,
        True,
    )
    label(856, 49, "Sheet: " + ("02" if detail else "01"), 14, True)
    line(22, 64, 978, 64)
    if detail:
        box(186, 204, 810, 256, 2)
        for i in range(186, 760, 12):
            line(i, 256, i + 52, 204)
        label(154, 260, "10 ±0.1", 15, False, 90)
        label(187, 314, "NOTE: Remove burrs after machining.", 15)
    else:
        box(164, 115, 836, 451, 2)
        for x, y, r in (
            [(60, 30, 6), (80 + 8 * b, 30, 3)]
            + ([] if b else [(25, 30, 4)])
            + [
                (x, y, 2.5)
                for x in ([10, 60, 110] if b else [10, 110])
                for y in (10, 50)
            ]
        ):
            x, y, r = 164 + 5.6 * x, 115 + 5.6 * y, 5.6 * r
            p.draw_circle((x, y), r, color=ink, width=1.9)
            line(x - r - 9, y, x + r + 9, y, 0.55)
            line(x, y - r - 9, x, y + r + 9, 0.55)
        for y in [171, 283, 395]:
            line(142, y, 860, y, 0.5, "[12 4 3 4] 0")
        for x in [220, 500, 780]:
            line(x, 104, x, 463, 0.5, "[12 4 3 4] 0")
        for x in (164, 836):
            line(x, 451, x, 494)
        line(164, 483, 836, 483)
        for x in (164, 836):
            line(x - 4, 487, x + 4, 479, 1.8)
        label(487, 479, "120", 14)
        for y in (115, 451):
            line(112, y, 164, y)
        line(122, 115, 122, 451)
        label(113, 292, "60", 14, False, 90)
        line(478, 257, 425, 204)
        line(425, 204, 330, 204)
        label(334, 198, "Ø12 ±0.05" if b else "Ø12 ±0.10", 16, True)
        line(794, 162, 878, 109)
        p.draw_circle((893, 101), 16, color=ink)
        label(889, 106, "2", 14, True)
        label(853, 405, "NOTE: Deburr", 12)
    line(22, 508, 978, 508, 1.5)
    line(592, 508, 592, 658)
    for x in (92, 319, 390):
        line(x, 508, x, 658)
    for i, row in enumerate(
        [
            ("ITEM", "PART NAME", "QTY", "MATERIAL"),
            ("1", "Fixture plate", "1", "Steel" if b else "Aluminum"),
            ("2", "Socket cap screw", "6" if b else "4", "A2-70"),
            ("3", "Locator assembly", "1", "Mixed"),
            ("3.1", "Dowel pin", "1", "Hardened steel"),
        ]
    ):
        line(22, 538 + i * 30, 592, 538 + i * 30)
        for x, t in zip([35, 109, 336, 407], row):
            label(x, 528 + i * 30, t, 13, i == 0)
    for i, (k, v) in enumerate(
        [
            ("Part number", "FP-120"),
            ("Revision", "AB"[b]),
            ("Material", "Steel" if b else "Aluminum"),
            ("Scale", "NTS"),
            ("Units", "mm"),
            ("Author", "M. Rao"),
            ("Date", "2026-05-12" if b else "2026-05-02"),
        ]
    ):
        label(608 + 184 * (i % 2), 535 + 36 * (i // 2), k + ": " + v, 13)


for b in (0, 1):
    d = f.open()
    for detail in [b, 1 - b]:
        sheet(d, b, detail)
    d.save(root / ("Fixture-" + "AB"[b] + ".pdf"), deflate=True, no_new_id=True)
    pix = d[b].get_pixmap(matrix=f.Matrix(3, 3))
    pix.save(root / ("Scan-" + "AB"[b] + ".png"))
    if not b:
        d[0].get_pixmap(matrix=f.Matrix(0.68, 0.68)).save(".work/check.png")
        q = f.open()
        p = q.new_page(width=1000, height=680)
        p.insert_text((50, 50), "Part no: M-4")
        p.insert_image(
            (22, 508, 592, 658),
            pixmap=d[0].get_pixmap(matrix=f.Matrix(3, 3), clip=(22, 508, 592, 658)),
        )
        q.save(root / "Mixed.pdf", deflate=True, no_new_id=True)
        im = Image.open(root / "Scan-A.png")
        im.convert("RGB").save(root / "Scan-A.jpg", quality=94)
        shifted = Image.new("RGB", im.size, "white")
        shifted.paste(im, (15, 9))
        shifted.save(root / "Shifted.png")
(root / "manifest.json").write_text(
    json.dumps(
        {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.iterdir())
            if p.suffix in [".pdf", ".step", ".png", ".jpg"]
        },
        indent=2,
    )
)
