import numpy as np
import pymupdf as fitz
import pytest

from app.extract import extract


@pytest.mark.parametrize(
    "name,want",
    [
        ("Scan-A.png", "Ø12 ±0.10"),
        ("Scan-B.png", "Ø12 ±0.05"),
        ("Scan-A.jpg", "Ø12 ±0.10"),
    ],
)
def test_scans(name, want):
    records = extract("samples/" + name, 0)
    r = next(r for r in records if want == r["fields"].get("text"))
    x, y, u, v = r["box"]
    assert x < 0.38 < u and y < 0.85 / 3 < v and r["flag"]


@pytest.mark.parametrize("size", [20, 32, 45])
@pytest.mark.parametrize("font", ["helv", "hebo"])
def test_polarity(size, font):
    from app.extract import read_signs

    for truth, guess in [
        ("Ø18", "@18"),
        ("±0.25", "+0.25"),
        ("+0.25", "+0.25"),
        ("018", "018"),
        ("18.00±0.20", "18.00+0.20"),
    ]:
        doc = fitz.open()
        p = doc.new_page(width=420, height=82)
        p.insert_text((10, 58), truth, fontsize=size, fontname=font)
        a = p.get_pixmap(colorspace=fitz.csGRAY)
        gray = np.frombuffer(a.samples, dtype="uint8").reshape(a.height, a.width)
        y, x = np.where(gray < 160)
        assert (
            read_signs(gray, x.min(), y.min(), x.max() + 1, y.max() + 1, guess) == truth
        )


def test_clipped_diameter_and_true_nine():
    from app.extract import read_signs

    for truth in ["Ø2.0", "92.0"]:
        p = fitz.open().new_page(width=200, height=62)
        p.insert_text((10, 49), truth, fontsize=38)
        a = p.get_pixmap(colorspace=fitz.csGRAY)
        gray = np.frombuffer(a.samples, dtype="uint8").reshape(a.height, a.width)
        y, x = np.where(gray < 160)
        assert (
            read_signs(gray, x.min() + 5, y.min(), x.max() + 1, y.max() + 1, "92.0")
            == truth
        )


def test_column_grid():
    from PIL import Image, ImageDraw

    from app.extract import grid

    im = Image.new("L", (500, 250), 255)
    draw = ImageDraw.Draw(im)
    for x in [5, 70, 240, 396, 495]:
        draw.line((x, 5, x, 245), fill=0, width=2)
    for y in [5, 65, 125, 185, 245]:
        draw.line((5, y, 495, y), fill=0, width=2)
    words = []
    for row, line in enumerate(
        [
            ("ITEM", "DESCRIPTION", "MATERIAL", "QTY"),
            ("2", "Cover", "Steel", "3"),
            ("3", "Nut", "Steel", "1"),
            ("4", "Screw", "A2", "6"),
        ]
    ):
        for x, t in zip([20, 95, 280, 445], line):
            words.append(
                (
                    x / 500,
                    (20 + 60 * row) / 250,
                    (x + 25) / 500,
                    (40 + 60 * row) / 250,
                    t,
                )
            )
    rows = grid(im, (0, 0, 1, 1), words)
    assert len(rows) == 3 and rows[-1]["fields"] == dict(
        item="4", name="Screw", qty="6", material="A2"
    )
    assert rows[0]["box"][1] == 65 / 250


@pytest.mark.parametrize("angle", [90, 180, 270])
def test_rotated_raster(tmp_path, angle):
    from PIL import Image

    file = tmp_path / "turned.png"
    with Image.open("samples/Scan-A.png") as im:
        im.rotate(angle, expand=True).save(file)
    records = extract(file, 0)
    r = next(r for r in records if r["fields"].get("text") == "Ø12 ±0.10")
    assert len([r for r in records if r["kind"] == "bom"]) == 4
    x, y = 0.37, 0.284
    for _ in range(angle // 90):
        x, y = y, 1 - x
    l, t, u, v = r["box"]
    assert l < x < u and t < y < v
