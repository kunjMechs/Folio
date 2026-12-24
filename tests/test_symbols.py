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
    assert len(rows) == 3 and rows[-1]["fields"] == {
        "item": "4",
        "name": "Screw",
        "qty": "6",
        "material": "A2",
    }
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


def test_secondary_unit_neighbour_does_not_swallow_dimension():
    from app.extract import parse

    records = parse(
        [(0.16, 0.4, 0.19, 0.425, "[2.65]"), (0.205, 0.4, 0.235, 0.425, "67.45")],
        "Vector",
    )
    assert [(r["fields"], r["box"]) for r in records] == [
        ({"text": "67.45"}, [0.205, 0.4, 0.235, 0.425])
    ]


def test_part_title_requires_independent_support():
    from app.extract import title_hints

    candidate = (0.8, 0.89, 0.90, 0.926, "ZX42")
    rows = []
    title_hints([candidate, (0.1, 0.1, 0.2, 0.11, "ZX42B")], rows)
    assert not rows
    title_hints([candidate, (0.1, 0.1, 0.2, 0.11, "ZX42 Housing")], rows)
    assert rows[0]["fields"] == {"part": "ZX42"} and rows[0]["flag"]


@pytest.mark.parametrize("mark", ["±", "+"])
def test_leaders_below_tolerance_do_not_change_sign(mark):
    from app.extract import read_signs

    p = fitz.open().new_page(width=420, height=120)
    p.insert_text((12, 60), "8.00" + mark + "0.35", fontsize=43)
    p.draw_line((24, 83), (49, 83), width=2)
    pix = p.get_pixmap(colorspace=fitz.csGRAY)
    gray = np.frombuffer(pix.samples, dtype="uint8").reshape(pix.height, pix.width)
    y, x = np.where(gray < 160)
    assert (
        read_signs(gray, x.min(), y.min(), x.max() + 1, y.max() + 1, "8.00+0.35")
        == "8.00" + mark + "0.35"
    )


def test_table_repairs_require_visible_digits():
    from app.extract import resolve_digits

    items = ["8", "9", "10s", "11", "11", "13", "14", "16", "18", "3.1"]
    observations = [
        set(),
        set(),
        {"10", "1"},
        set(),
        {"12"},
        set(),
        set(),
        {"15"},
        {"15"},
        set(),
    ]
    assert resolve_digits(items, observations) == [
        "8",
        "9",
        "10",
        "11",
        "12",
        "13",
        "14",
        "16",
        "18",
        "3.1",
    ]
    assert resolve_digits(["8", "9", "", "11"], [set()] * 4) == ["8", "9", "", "11"]


def test_number_evidence_survives_a_broken_neighbour():
    from app.extract import resolve_digits

    values = ["27", "2B", "29", "300"]
    assert resolve_digits(
        values, [set(), {"28"}, {"29"}, {"30"}], {1: "28", 3: "30"}
    ) == [
        "27",
        "28",
        "29",
        "30",
    ]
    assert resolve_digits(["7", "8", "8", "10"], [set(), set(), {"8", "9"}, set()]) == [
        "7",
        "8",
        "8",
        "10",
    ]


def test_keep_nonsequential_part_codes_without_corroborating_ink():
    from app.extract import resolve_digits

    for code in ["200", "020", "20A", "2.0"]:
        assert resolve_digits(["18", "19", code], [set(), set(), {"20"}])[-1] == code


@pytest.mark.parametrize("name", ["Scan-A.png", "Scan-B.png", "Scan-A.jpg"])
def test_sideways_dimension_on_upright_scan(name):
    rows = extract("samples/" + name, 0)
    callouts = [r for r in rows if r["kind"] == "callout"]
    assert len([r for r in callouts if r["detail"]["type"] != "balloon"]) == 4
    assert [
        r["fields"]["text"] for r in callouts if r["detail"]["type"] == "balloon"
    ] == ["2"]
    (dimension,) = [r for r in callouts if r["fields"] == {"text": "60"}]
    x, y, u, v = dimension["box"]
    assert x < 0.108 < u and y < 0.418 < v and dimension["flag"]
    parts = [r["fields"] for r in rows if r["kind"] == "bom"]
    newer = "Scan-B" in name
    assert parts == [
        {
            "item": "1",
            "name": "Fixture plate",
            "qty": "1",
            "material": "Steel" if newer else "Aluminum",
        },
        {
            "item": "2",
            "name": "Socket cap screw",
            "qty": "6" if newer else "4",
            "material": "A2-70",
        },
        {"item": "3", "name": "Locator assembly", "qty": "1", "material": "Mixed"},
        {"item": "3.1", "name": "Dowel pin", "qty": "1", "material": "Hardened steel"},
    ]


@pytest.mark.parametrize("quality", [50, 75, 94])
def test_balloons_survive_jpeg_compression(tmp_path, quality):
    from PIL import Image

    from app.extract import balloons

    p = fitz.open().new_page(width=1000, height=680)
    want = ["1", "2", "7", "12", "38"]
    for k, t in enumerate(want):
        x = 120 + 170 * k
        p.draw_circle((x, 300), 16, color=(0.1, 0.18, 0.26))
        p.insert_text((x - 4 * len(t), 305), t, fontsize=14, fontname="hebo")
        p.draw_line((x - 11, 311), (x - 60, 380))
    file = tmp_path / "a.jpg"
    pix = p.get_pixmap(dpi=216)
    Image.frombytes("RGB", (pix.width, pix.height), pix.samples).save(
        file, quality=quality
    )
    with Image.open(file) as im:
        found = balloons(im.convert("RGB"), (0, 0, 1, 1))
    assert sorted(r["fields"]["text"] for r in found) == sorted(want)
