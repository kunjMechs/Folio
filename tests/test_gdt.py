import io
import json
from pathlib import Path

import pymupdf as fitz
import pytest
from PIL import Image

from app import extract

CJK = fitz.Font("cjk")


def drawn(p, symbol, x, y):
    if symbol == "⏤":
        p.draw_line((x + 4, y + 9), (x + 18, y + 9), width=0.8)
    elif symbol == "⌯":
        for dy, half in ((5, 4), (9, 7), (13, 4)):
            p.draw_line((x + 11 - half, y + dy), (x + 11 + half, y + dy), width=0.8)
    elif symbol == "⌖":
        p.draw_circle((x + 11, y + 9), 4, width=0.8)
        p.draw_line((x + 4, y + 9), (x + 18, y + 9), width=0.8)
        p.draw_line((x + 11, y + 2), (x + 11, y + 16), width=0.8)
    else:
        w = fitz.TextWriter(p.rect)
        w.append((x + 4, y + 14), symbol, font=CJK, fontsize=14)
        w.write_text(p)


def frame(p, x, y, symbol, tolerance, *datums):
    at = x
    for k, (width, t) in enumerate(
        [(22, symbol), (12 + 6 * len(tolerance), tolerance)] + [(16, d) for d in datums]
    ):
        p.draw_rect((at, y, at + width, y + 18), width=0.6)
        if k:
            p.insert_text((at + 5, y + 13), t, fontsize=11)
        else:
            drawn(p, t, at, y)
        at += width
    return at


def picture(p, quality=80):
    x = p.get_pixmap(dpi=300)
    b = io.BytesIO()
    Image.frombytes("RGB", (x.width, x.height), x.samples).save(
        b, "JPEG", quality=quality
    )
    return Image.open(b).convert("RGB")


def read(p):
    return extract.frames(picture(p), (0, 0, 1, 1), [])[0]


@pytest.mark.parametrize("symbol", "⏤○⌒⊥∠∥⌖◎⌯↗")
def test_symbol_on_a_scan_is_read(symbol):
    p = fitz.open().new_page(width=842, height=595)
    frame(p, 200, 200, symbol, "0.05", "A", "B")
    (row,) = read(p)
    assert row["fields"]["text"] == f"{symbol} 0.05 A B"
    assert row["detail"]["symbol"] == symbol and row["detail"]["nominal"] == 0.05
    assert row["flag"]
    x, y, _u, v = row["box"]
    assert abs(x * 842 - 200) < 2 and abs(y * 595 - 200) < 2 and v * 595 < 220


def test_frame_joined_to_a_leader_and_a_stacked_frame_are_both_read():
    p = fitz.open().new_page(width=842, height=595)
    end = frame(p, 200, 200, "⊥", "0.1", "A")
    p.draw_line((end, 209), (end + 40, 209), width=0.6)
    p.draw_line((end + 40, 209), (end + 200, 400), width=0.6)
    frame(p, 200, 218, "∥", "0.25", "B")
    assert sorted(r["fields"]["text"] for r in read(p)) == ["∥ 0.25 B", "⊥ 0.1 A"]


def test_diameter_zone_is_kept():
    p = fitz.open().new_page(width=842, height=595)
    frame(p, 200, 200, "⌖", "Ø0.25", "A", "B", "C")
    assert [r["fields"]["text"] for r in read(p)] == ["⌖ Ø0.25 A B C"]


def test_ordinary_ruled_rows_are_not_tolerance_frames():
    p = fitz.open().new_page(width=842, height=595)
    for k, cells in enumerate(
        [("1", "0.25", "A"), ("O", "12", "B"), ("REV", "0.5", "C"), ("I", "0.1", "D")]
    ):
        at = 100
        for t in cells:
            p.draw_rect((at, 80 + 50 * k, at + 40, 98 + 50 * k), width=0.6)
            p.insert_text((at + 5, 93 + 50 * k), t, fontsize=11)
            at += 40
    assert read(p) == []


def test_a_mark_that_is_no_symbol_stays_unknown():
    p = fitz.open().new_page(width=842, height=595)
    frame(p, 200, 200, "⏤", "0.05", "A")
    p.draw_rect((203, 203, 219, 215), fill=(0, 0, 0))
    (row,) = read(p)
    assert row["detail"]["symbol"] is None and row["flag"]
    assert row["fields"]["text"] == "? 0.05 A" and row["detail"]["nominal"] == 0.05


@pytest.mark.parametrize("turns", [1, 2, 3])
def test_turned_scan_keeps_its_frames(tmp_path, turns):
    file = tmp_path / "turned.png"
    p = fitz.open("samples/Fixture-A.pdf")[0]
    frame(p, 640, 350, "⊥", "0.05", "A")
    picture(p).rotate(90 * turns, expand=True).save(file)
    rows = extract.extract(file, 0)
    assert "⊥ 0.05 A" in [r["fields"].get("text") for r in rows]


def test_nist_labels_are_well_formed():
    sheets = json.loads(Path("samples/gdt.json").read_text())["sheets"]
    assert sum(len(s["frames"]) for s in sheets if s["held_out"]) == 44
    assert all(t[0] in extract.GDT for s in sheets for t in s["frames"])


def test_thinning_keeps_a_diagonal_stroke_connected():
    import cv2
    import numpy as np

    from app import gdt

    for width in (2, 3, 4, 5, 8):
        ink = np.zeros((64, 64), np.uint8)
        cv2.line(ink, (6, 57), (57, 6), 1, width)
        a = gdt.thin(ink)
        assert a.sum() >= 40
        assert cv2.connectedComponents(a.astype("uint8"), connectivity=8)[0] == 2


def test_outlined_cad_export_keeps_its_frames(tmp_path):
    source = fitz.open().new_page(width=842, height=595)
    frame(source, 200, 200, "⌖", "Ø0.25", "A", "B")
    for k in range(160):
        source.draw_line((40 + 4 * k, 400), (42 + 4 * k, 420), width=0.4)
    svg = source.get_svg_image(text_as_path=True).encode()
    file = tmp_path / "outlined.pdf"
    file.write_bytes(fitz.open(stream=svg, filetype="svg").convert_to_pdf())
    assert not fitz.open(file)[0].get_text().strip()
    rows = extract.extract(file, 0)
    assert "⌖ Ø0.25 A B" in [r["fields"].get("text") for r in rows]
